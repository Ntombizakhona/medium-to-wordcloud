const $ = (id) => document.getElementById(id);
const statusEl = $("status");
const result = $("result");
const pasteForm = $("paste-form");
const showPasteButton = $("show-paste");

function showPaste() {
  pasteForm.hidden = false;
  showPasteButton.hidden = true;
  $("paste-text").focus();
}

async function generate(body, button) {
  result.hidden = true;
  button.disabled = true;
  statusEl.textContent = "Generating...";
  try {
    const resp = await fetch("/api/cloud", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
    const data = await resp.json().catch(() => ({}));
    if (!resp.ok) {
      // The link was fine but Medium wouldn't share the text: offer the paste box.
      if (data.can_paste) showPaste();
      throw new Error(data.error || "Something went wrong. Please try again.");
    }
    $("img").src = data.image;
    $("download").href = data.image;
    $("caption").textContent = data.title;
    result.hidden = false;
    statusEl.textContent = "";
  } catch (err) {
    statusEl.textContent = err.message;
  } finally {
    button.disabled = false;
  }
}

$("form").addEventListener("submit", (e) => {
  e.preventDefault();
  generate({ url: $("url").value.trim() }, $("go"));
});

pasteForm.addEventListener("submit", (e) => {
  e.preventDefault();
  generate({ text: $("paste-text").value }, $("paste-go"));
});

showPasteButton.addEventListener("click", showPaste);
