"""How the 3D world is shaded. The desktop (OpenGL) and websites (WebGL) use the same code."""

from functools import lru_cache

from pyengine.core import Part

from .math3d import cross, dot, normalize


MATERIALS = {name: index for index, name in enumerate((*Part.material.choices, "land", "water"))}
VERTEX = """#version 330
in vec3 position; in vec3 normal; in vec2 spot;
uniform mat4 camera; uniform mat4 model; uniform mat3 turn; uniform vec3 extent;
out vec3 v_world; out vec3 v_normal; out vec3 v_local; out vec3 v_face; out vec2 v_spot;
void main() {
    vec4 world = model * vec4(position, 1.0);
    v_world = world.xyz; v_spot = spot;
    v_normal = turn * normalize(normal / max(extent, 1e-4));  // right when stretched, too
    v_local = position * extent; v_face = normal;
    gl_Position = camera * world;
}"""
# Colours are worked out as amounts of light, and turned back into screen colours at the end.
SHOW = """
uniform vec3 sky_top; uniform vec3 sky_horizon;
vec3 sky(vec3 way) {
    vec3 above = mix(sky_horizon, sky_top, pow(clamp(way.z, 0.0, 1.0), 0.6));
    return mix(sky_horizon * vec3(0.50, 0.53, 0.58), above, smoothstep(-0.10, 0.004, way.z));
}
vec3 screen(vec3 light) { return pow(clamp(light, 0.0, 1.0), vec3(1.0 / 2.2)); }
"""
FRAGMENT = """#version 330
in vec3 v_world; in vec3 v_normal; in vec3 v_local; in vec3 v_face; in vec2 v_spot;
uniform vec3 extent; uniform bool textured; uniform bool mapped; uniform float tile; uniform sampler2D picture;
uniform bool shadowed; uniform mat4 sun_view; uniform sampler2DShadow shadow_map;
uniform vec3 color; uniform vec3 ambient; uniform vec3 sun; uniform vec3 sun_color;
uniform vec3 cliff_color; uniform vec3 high_color; uniform float high_at;
uniform int lights;  // place and range; colour and the cosine of the beam; aim and shadow number
uniform vec4 light_place[16]; uniform vec4 light_color[16]; uniform vec4 light_aim[16];
uniform sampler2DShadow lamp_map;
uniform vec3 eye; uniform vec3 fog_color; uniform vec2 fog;
uniform int material; uniform float alpha; uniform float moment;
out vec4 result;
""" + SHOW + """
float dice(vec2 p) {
    p = fract(p * vec2(0.1031, 0.1030)); p += dot(p, p.yx + 33.33); return fract((p.x + p.y) * p.y);
}
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
    return mix(mix(dice(i), dice(i + vec2(1, 0)), f.x),
               mix(dice(i + vec2(0, 1)), dice(i + vec2(1, 1)), f.x), f.y);
}
float cloud(vec2 p) { return noise(p) * 0.5 + noise(p * 2.3) * 0.3 + noise(p * 5.1) * 0.2; }
float lines(vec2 p, float wide) {  // 1 on the edges of unit squares
    vec2 near = (0.5 - abs(fract(p) - 0.5)) / max(fwidth(p), 1e-5);
    return 1.0 - clamp(min(near.x, near.y) - wide, 0.0, 1.0);
}
// How much of lamp i gets here: its shadow picture holds the six sides of a cube around it.
float open_to(int i) {
    vec3 d = v_world + normalize(v_normal) * 0.12 - light_place[i].xyz, a = abs(d);
    int axis = a.x > a.y && a.x > a.z ? 0 : a.y > a.z ? 1 : 2;
    float deep = a[axis], far = max(0.2, light_place[i].w), near = 0.1;
    vec2 at = (axis == 0 ? d.yz : axis == 1 ? d.xz : d.xy) / (deep * 1.01) * 0.5 + 0.5;
    float z = (far + near - 2.0 * far * near / max(deep * 0.996 - 0.03, near)) / (far - near) * 0.5 + 0.5;
    vec2 size = vec2(textureSize(lamp_map, 0));
    vec2 tile = vec2(size.x / 6.0), corner = vec2(axis * 2 + (d[axis] < 0.0 ? 1 : 0),
                                                  light_aim[i].w) * tile;
    float open = 0.0;
    for (int x = 0; x < 3; x++)
        for (int y = 0; y < 3; y++) {
            vec2 spot = clamp(at * tile + (vec2(x, y) - 1.0) * 1.3, vec2(1.0), tile - 1.0);
            open += texture(lamp_map, vec3((corner + spot) / size, z));
        }
    return open / 9.0;
}
void main() {
    vec3 n = normalize(v_normal), toward = normalize(eye - v_world);
    // Lay patterns and pictures on whichever side of the part this is.
    vec3 face = abs(v_face);
    vec2 at, span;
    if (material == MATERIAL_land || (face.z >= face.x && face.z >= face.y)) {
        at = v_local.xy; span = extent.xy;
    } else if (face.x >= face.y) { at = v_local.yz; span = extent.yz; }
    else { at = v_local.xz; span = extent.xz; }
    vec3 surface = color;
    float cover = alpha;
    if (textured) {
        vec4 dye = texture(picture, mapped ? v_spot : tile > 0.0 ? at / tile : at / span + 0.5);
        surface *= pow(dye.rgb, vec3(2.2));
        if (mapped) cover *= dye.a;
    }
    float gloss = 0.25, height = 0.0, deep = 0.0;  // deep: how far the pattern goes in
    float clear = clamp(1.6 - 7.0 * max(fwidth(at).x, fwidth(at).y), 0.0, 1.0);  // from nearby
    if (material == MATERIAL_wood) {
        float plank = floor(at.y / 0.8);
        float grain = cloud(vec2(at.x * 0.7 + dice(vec2(plank, 3.0)) * 40.0, at.y * 9.0));
        float gap = smoothstep(0.0, 0.05, 0.5 - abs(fract(at.y / 0.8) - 0.5));
        surface *= (0.55 + 0.75 * mix(0.5, grain, clear) + 0.15 * dice(vec2(plank, 7.0)))
            * mix(0.35, 1.0, gap);
        height = gap * (1.0 + grain * 0.15); deep = 0.03; gloss = 0.12;
    } else if (material == MATERIAL_brick) {
        vec2 q = at / vec2(1.2, 0.6);
        q.x += 0.5 * mod(floor(q.y), 2.0);
        vec2 edge = (0.5 - abs(fract(q) - 0.5)) * vec2(1.2, 0.6);
        float body = smoothstep(0.02, 0.06, min(edge.x, edge.y));
        vec3 fired = surface * (0.70 + 0.35 * dice(floor(q)) + 0.3 * mix(0.5, cloud(at * 5.0), clear));
        surface = mix(vec3(0.36, 0.34, 0.31), fired, body);
        height = body; deep = 0.05; gloss = 0.03;
    } else if (material == MATERIAL_concrete) {
        height = cloud(at * 6.0);
        surface *= 0.72 + 0.25 * cloud(at * 0.6) + 0.3 * mix(0.5, height, clear);
        deep = 0.012; gloss = 0.04;
    } else if (material == MATERIAL_grass) {
        height = cloud(at * vec2(9.0, 8.0));
        surface *= 0.35 + 0.55 * cloud(at * 0.5) + 0.75 * mix(0.5, height, clear);
        deep = 0.10; gloss = 0.0;
    } else if (material == MATERIAL_sand) {
        height = cloud(at * 14.0) * 0.5 + 0.5 * sin(at.y * 5.0 + 4.0 * cloud(at * 0.5));
        surface *= 0.85 + 0.2 * cloud(at * 0.8) + 0.15 * mix(0.0, height, clear);
        deep = 0.02; gloss = 0.0;
    } else if (material == MATERIAL_grid) {
        surface = mix(surface, surface * 1.5 + 0.02, 0.45 * lines(at, 0.0) * clear
                      + 0.9 * lines(at / 4.0, 0.5));
        gloss = 0.08;
    } else if (material == MATERIAL_land) {
        height = cloud(at * vec2(2.9, 2.6));
        float high = smoothstep(-1.5, 1.5, v_local.z - high_at + 4.0 * (cloud(at * 0.25) - 0.5));
        surface = mix(mix(surface, high_color, high), cliff_color, 1.0 - smoothstep(0.68, 0.80, n.z));
        surface *= 0.55 + 0.5 * cloud(at * 0.15) + 0.4 * mix(0.5, height, clear);
        deep = 0.12; gloss = 0.0;
    } else if (material == MATERIAL_metal) {
        surface *= 0.9 + 0.2 * mix(0.5, noise(at * vec2(1.5, 60.0)), clear);
        gloss = 0.8;
    } else if (material == MATERIAL_glass) gloss = 1.0;
    else if (material == MATERIAL_water) {
        gloss = 0.9;
        vec2 p = v_world.xy, one = p * 0.35 + moment * vec2(0.25, 0.14),
            two = p * 0.9 - moment * vec2(0.20, 0.33);
        vec2 tip = vec2(noise(one + vec2(0.2, 0.0)) - noise(one - vec2(0.2, 0.0)),
                        noise(one + vec2(0.0, 0.2)) - noise(one - vec2(0.0, 0.2)))
            + 0.6 * vec2(noise(two + vec2(0.2, 0.0)) - noise(two - vec2(0.2, 0.0)),
                         noise(two + vec2(0.0, 0.2)) - noise(two - vec2(0.0, 0.2)));
        n = normalize(n - vec3(tip, 0.0) * 0.5 * abs(n.z) / (1.0 + 0.02 * length(v_world - eye)));
    }
    if (deep > 0.0 && clear > 0.0) {  // tilt the surface to follow its pattern
        vec3 across = dFdx(v_world), down = dFdy(v_world);
        vec3 one = cross(down, n), two = cross(n, across);
        float area = dot(across, one);
        vec3 slope = sign(area) * (dFdx(height) * one + dFdy(height) * two);
        n = normalize(abs(area) * n - deep * clear * slope);
    }
    float lit_by_sun = 1.0;
    if (shadowed) {
        float bias = 0.0004 + 0.0016 * (1.0 - clamp(dot(n, sun), 0.0, 1.0));
        vec3 p = (sun_view * vec4(v_world + normalize(v_normal) * 0.05, 1.0)).xyz * 0.5 + 0.5;
        vec3 inside = min(p, 1.0 - p);
        float edge = clamp(min(inside.x, inside.y) * 12.0, 0.0, 1.0) * step(0.0, inside.z);
        if (edge > 0.0) {
            vec2 texel = 1.2 / vec2(textureSize(shadow_map, 0));
            float open = 0.0;
            for (int x = 0; x < 4; x++)
                for (int y = 0; y < 4; y++)
                    open += texture(shadow_map, vec3(p.xy + (vec2(x, y) - 1.5) * texel, p.z - bias));
            lit_by_sun = mix(1.0, open / 16.0, edge);
        }
    }
    // The sky lights what faces up most; a little sunlight bounces back onto the far sides.
    vec3 light = ambient * mix(vec3(0.62, 0.60, 0.58), vec3(1.22, 1.25, 1.30), n.z * 0.5 + 0.5)
        + ambient * 0.45 * max(dot(n, normalize(vec3(-sun.xy, 0.15))), 0.0)
        + sun_color * max(dot(n, sun), 0.0) * 1.15 * lit_by_sun;
    vec3 glints = vec3(0.0);
    for (int i = 0; i < lights; i++) {
        vec3 to = light_place[i].xyz - v_world;
        float fade = clamp(1.0 - length(to) / light_place[i].w, 0.0, 1.0);
        if (fade <= 0.0) continue;
        to = normalize(to);
        float edge = light_color[i].w;  // of the beam; below -1 there is none
        if (edge > -1.0)
            fade *= sqrt(smoothstep(edge, mix(edge, 1.0, 0.35), dot(-to, light_aim[i].xyz)));
        if (light_aim[i].w >= 0.0 && fade > 0.0) fade *= sqrt(open_to(i));
        vec3 arrives = light_color[i].rgb * fade * fade;
        light += arrives * max(dot(n, to), 0.0) * 1.4;
        glints += arrives * pow(max(dot(n, normalize(to + toward)), 0.0), mix(12.0, 180.0, gloss));
    }
    float rim = pow(1.0 - max(dot(n, toward), 0.0), 5.0);
    float shine = pow(max(dot(n, normalize(sun + toward)), 0.0), mix(12.0, 180.0, gloss));
    vec3 mirror = sky(reflect(-toward, n));
    vec3 lit = surface * light + (mirror * rim * 0.35 + (sun_color * shine * lit_by_sun + glints) * gloss * 0.55)
        * smoothstep(0.0, 0.05, gloss);
    if (material == MATERIAL_metal)
        lit = surface * (light * 0.5 + mix(mirror, vec3(dot(mirror, vec3(0.33))), 0.45)
                         * mix(0.6, 1.1, rim)) + glints + sun_color * shine * lit_by_sun;
    if (material == MATERIAL_glass) {
        lit = mix(surface * light, mirror, 0.25 + 0.65 * rim) + sun_color * shine * lit_by_sun;
        cover *= mix(0.38, 0.95, rim);
    }
    if (material == MATERIAL_water) {
        float across = 0.06 + 0.94 * pow(1.0 - abs(dot(n, toward)), 4.0);
        lit = mix(surface * light, mirror, across * 0.8) + sun_color * shine * lit_by_sun;
        cover = max(cover, across);
    }
    vec3 bright = max(lit - 0.7, 0.0);  // ease the brightest parts toward white
    lit = min(lit, 0.7) + 0.3 * (1.0 - exp(-bright / 0.3));
    if (material == MATERIAL_neon) lit = surface;  // glows: nothing dims it
    vec3 shown = screen(lit);
    if (fog.y > 0.0)
        shown = mix(shown, screen(fog_color),
                    clamp((length(v_world - eye) - fog.x) / fog.y, 0.0, 1.0));
    result = vec4(shown, cover);
}"""
for _name, _index in MATERIALS.items():
    FRAGMENT = FRAGMENT.replace(f"MATERIAL_{_name}", str(_index))
SKY_VERTEX = """#version 330
in vec2 position; uniform vec3 right; uniform vec3 up; uniform vec3 forward; out vec3 way;
void main() {
    way = forward + right * position.x + up * position.y;
    gl_Position = vec4(position, 0.0, 1.0);
}"""
SKY_FRAGMENT = """#version 330
in vec3 way; uniform vec3 sun; uniform vec3 sun_color; out vec4 result;
""" + SHOW + """
void main() {
    vec3 d = normalize(way);
    float near = max(dot(d, sun), 0.0) * smoothstep(-0.02, 0.05, d.z);
    vec3 glow = sun_color * (smoothstep(0.9994, 0.9998, near) * 3.0 + pow(near, 350.0) * 0.5
                             + pow(near, 12.0) * 0.10);
    result = vec4(screen(sky(d) + glow), 1.0);
}"""
DEPTH_VERTEX = """#version 330
in vec3 position; uniform mat4 camera; uniform mat4 model;
void main() { gl_Position = camera * model * vec4(position, 1.0); }"""
DEPTH_FRAGMENT = """#version 330
out vec4 result;
void main() { result = vec4(1.0); }"""
SHADOW_PIXELS = 2048


@lru_cache(4096)
def light(color, scale=1.0):
    """A screen colour (0 to 255) as amounts of light, which can be added and multiplied."""
    return tuple((c / 255) ** 2.2 * scale for c in color)


def sun_view(centre, toward_sun, radius):
    """The matrix that looks along the sunlight at everything within radius of centre."""
    forward = tuple(-c for c in normalize(toward_sun))
    right = normalize(cross(forward, (0, 1, 0) if abs(forward[2]) > 0.99 else (0, 0, 1)))
    up = cross(right, forward)
    depth = radius * 3
    step = 2 * radius / SHADOW_PIXELS  # whole steps, so that shadows do not crawl as it moves
    centre = [sum(round(dot(axis, centre) / step) * step * axis[i] for axis in (right, up))
              + dot(forward, centre) * forward[i] for i in range(3)]
    matrix = []
    for axis in range(3):
        matrix += [right[axis] / radius, up[axis] / radius, forward[axis] / depth, 0]
    return matrix + [-dot(right, centre) / radius, -dot(up, centre) / radius,
                     -dot(forward, centre) / depth, 1]
