# Veyra language design (shelved)

> Shelved: PyEngine will offer Python, mypyc-compiled Python and C scripts instead (section 5 of `ARCHITECTURE.md`). Kept in case you want it later.

Veyra is the scripting language of PyEngine: Python's syntax, static types, compiled to native code. No compiler exists yet.

## 1. Why static types

One test loop (20 million steps of simple float maths), run once each on Linux:

| How it ran | Time | Against CPython |
| --- | --- | --- |
| CPython 3.13 | 0.598 s | 1x |
| The same typed code compiled by `mypyc` | 0.089 s | about 7x faster |
| Hand-written C, compiled by `zig cc -O2` | 0.042 s | about 14x faster |

The C version is what Veyra's output should aim for. It is not a measurement of Veyra, and real scripts will gain different amounts. Code that mostly waits on drawing or physics will gain little.

## 2. What it looks like

```python
class Spinner:
    speed: float = 90.0
    turns: int = 0

def step(s: Spinner, dt: float) -> None:
    angle = s.speed * dt      # local type is worked out: float
    if angle > 360.0:
        s.turns += 1
```

Rule: types are **required** on parameters, return values and class fields, and **worked out** for local variables.

## 3. Differences from Python

| Python | Veyra |
| --- | --- |
| A variable can change type | One type for its whole life |
| Attributes can be added at any time | Fields are fixed by the class |
| Integers have no size limit | `int` is 64-bit; overflow stops the script with an error |
| `eval`, `exec`, monkey-patching | Not available |
| `import` any Python package | Veyra modules and engine modules only |
| Multiple inheritance | Single inheritance |

Kept the same: indentation, `def`, `class`, `if`, `for`, `while`, f-strings, lists, dicts, `async`/`await`.

## 4. Types in the first versions

`int`, `float`, `bool`, `str`, `list[T]`, `dict[K, V]`, `tuple`, `T | None`, classes, and the engine types (`Vector2`, `Vector3`, `Color`, `Part`, ...).

## 5. How the compiler works

```
file.vey -> parse -> type check -> Veyra IR -> C source -> C compiler -> library the engine loads
```

| Choice | Proposed | Why |
| --- | --- | --- |
| Compiler written in | Python | Fastest to build; it only runs when scripts change |
| Parser | Python's `ast` module | The syntax is Python's, so no parser to write |
| Output | C | Readable, debuggable, well optimised |
| C compiler | Zig (`pip install ziglang`) | Users install nothing else. Tried on Linux only |
| Memory | Reference counting | Predictable, no long pauses; reference cycles need weak references |

## 6. Effect on the engine

1. **Object data must live in native memory.** If every `part.position.x` calls back into Python, most of the speed is lost. The core of the object tree becomes native structures that Veyra reads directly; the Python editor reaches them through bindings. This changes sections 3 and 4 of `ARCHITECTURE.md`.
2. **Play mode runs in its own process.** A crash or endless loop in a script then cannot take down the editor.
3. **Compiled scripts are still not sandboxed.** A project from someone else can still do harm, so the trust prompt stays.
4. **Exported programs ship compiled scripts**, so the end user needs no compiler.

## 7. Build order

| Step | Build | Done when |
| --- | --- | --- |
| V1 | functions, numbers, `bool`, `if`, `while`, `for range`, type errors with file and line | the test loop compiles, matches Python's result and runs within 1.5x of the C time |
| V2 | `str`, `list`, `dict`, classes, modules, memory management | tests give the same output as Python; a memory checker finds no leaks |
| V3 | engine types, events, hot reload | a Veyra script moves a part |
| V4 | `async`/`wait`, exceptions | the scheduler runs several waiting scripts |

Every feature is tested by running the same program in Python and in Veyra and comparing the output, except for the differences in section 3.

## 8. Open decisions

| # | Question | Proposed answer |
| --- | --- | --- |
| 1 | Is the engine itself still written in Python? | Yes: Python editor, native object data, Veyra for user scripts |
| 2 | What to build first? | V1 and V2, before the engine core |
| 3 | File extension | `.vey` |
