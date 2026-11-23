const form = document.getElementById("form");
const statusEl = document.getElementById("status");
const result = document.getElementById("result");
const button = document.getElementById("go");

form.addEventListener("submit", async (e) => {
  e.preventDefault();
  result.hidden = true;
  button.disabled = true;
  statusEl.textContent = "Generating...";
  try {
    const resp = await fetch("/api/cloud", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url: document.getElementById("url").value.trim() }),
    });
    const data = await resp.json();
    if (!resp.ok) throw new Error(data.error || "Something went wrong.");
    document.getElementById("img").src = data.image;
    document.getElementById("download").href = data.image;
    document.getElementById("caption").textContent = data.title;
    result.hidden = false;
    statusEl.textContent = "";
  } catch (err) {
    statusEl.textContent = err.message;
  } finally {
    button.disabled = false;
  }
});
