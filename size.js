// The download size: from the newest release's .zip when GitHub can tell us, else what the page says.
const GB80 = 80e9;
function show(bytes) {
  const text = bytes < 999500 ? Math.round(bytes / 1e4) * 10 + "\u00a0KB" : (bytes / 1e6).toFixed(1) + "\u00a0MB";
  for (const spot of document.querySelectorAll("[data-size]")) spot.textContent = text;
  const copies = Number((GB80 / bytes).toPrecision(3));
  document.querySelector("[data-copies]").textContent = copies.toLocaleString("en");
  document.querySelector(".dot").style.setProperty("--dot", Math.sqrt(bytes / GB80));
}
fetch("https://api.github.com/repos/Hector6729/pyEngine/releases/latest")
  .then(answer => answer.ok ? answer.json() : null)
  .then(release => {
    const zip = release?.assets.find(file => file.name.endsWith(".zip"));
    if (!zip) return;
    show(zip.size);
    document.querySelector("[data-download]").href = zip.browser_download_url;
  })
  .catch(() => {});

// Videos play only while they can be seen, and not at all for people who prefer less motion.
const videos = [...document.querySelectorAll("video")], motion = document.getElementById("motion");
let paused = matchMedia("(prefers-reduced-motion: reduce)").matches;
const seen = new Set();
function update() {
  motion.textContent = paused ? "Play the videos" : "Pause the videos";
  for (const video of videos) {
    if (!paused && seen.has(video)) video.play().catch(() => {}); else video.pause();
  }
}
const watch = new IntersectionObserver(changes => {
  for (const change of changes) seen[change.isIntersecting ? "add" : "delete"](change.target);
  update();
}, { threshold: 0.25 });
videos.forEach(video => watch.observe(video));
motion.onclick = () => { paused = !paused; update(); };
update();

for (const button of document.querySelectorAll(".command button")) button.onclick = async () => {
  const code = button.previousElementSibling;
  try { await navigator.clipboard.writeText(code.textContent); button.textContent = "Copied"; }
  catch { getSelection().selectAllChildren(code); button.textContent = "Selected"; }
  setTimeout(() => button.textContent = "Copy", 1600);
};
