(function () {
  const $ = (id) => document.getElementById(id);

  const state = {
    mode: "file",       // "file" | "url"
    file: null,
    url: "",
  };

  // ===== Health / model tag =====
  fetch("/health")
    .then((r) => r.json())
    .then((d) => { $("modelTag").textContent = "model: " + (d.model || "unknown"); })
    .catch(() => { $("modelTag").textContent = "model: offline"; });

  // ===== Tabs =====
  document.querySelectorAll(".tab").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-pane").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      const tab = btn.dataset.tab;
      $(`pane-${tab}`).classList.add("active");
      state.mode = tab;
      updateSubmit();
      updatePreview();
    });
  });

  // ===== File input & dropzone =====
  const dropzone = $("dropzone");
  const fileInput = $("fileInput");

  dropzone.addEventListener("click", () => fileInput.click());
  ["dragenter", "dragover"].forEach((ev) =>
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.add("dragover");
    })
  );
  ["dragleave", "drop"].forEach((ev) =>
    dropzone.addEventListener(ev, (e) => {
      e.preventDefault();
      dropzone.classList.remove("dragover");
    })
  );
  dropzone.addEventListener("drop", (e) => {
    const f = e.dataTransfer.files && e.dataTransfer.files[0];
    if (f) setFile(f);
  });
  fileInput.addEventListener("change", (e) => {
    const f = e.target.files && e.target.files[0];
    if (f) setFile(f);
  });

  function setFile(f) {
    state.file = f;
    updateSubmit();
    updatePreview();
  }

  // ===== URL input =====
  $("urlInput").addEventListener("input", (e) => {
    state.url = e.target.value.trim();
    updateSubmit();
    updatePreview();
  });

  // ===== Preview =====
  function updatePreview() {
    const preview = $("preview");
    const img = $("previewImg");
    const meta = $("previewMeta");

    if (state.mode === "file" && state.file) {
      const reader = new FileReader();
      reader.onload = (e) => { img.src = e.target.result; };
      reader.readAsDataURL(state.file);
      meta.textContent = `${state.file.name} · ${(state.file.size / 1024).toFixed(1)} KB`;
      preview.hidden = false;
    } else if (state.mode === "url" && state.url) {
      img.src = state.url;
      meta.textContent = state.url;
      preview.hidden = false;
    } else {
      preview.hidden = true;
    }
  }

  function updateSubmit() {
    const ok =
      (state.mode === "file" && state.file) ||
      (state.mode === "url" && state.url);
    $("submitBtn").disabled = !ok;
  }

  // ===== Submit =====
  $("submitBtn").addEventListener("click", async () => {
    const btn = $("submitBtn");
    const label = btn.querySelector(".btn-label");
    const spinner = btn.querySelector(".spinner");
    btn.disabled = true;
    label.textContent = "检测中...";
    spinner.hidden = false;

    $("emptyResult").hidden = true;
    $("result").hidden = true;
    $("errorBox").hidden = true;

    try {
      const fd = new FormData();
      if (state.mode === "file") fd.append("file", state.file);
      else fd.append("url", state.url);

      const resp = await fetch("/image/nsfw", { method: "POST", body: fd });
      const data = await resp.json();

      if (!resp.ok) {
        throw new Error(JSON.stringify(data, null, 2));
      }
      renderResult(data);
    } catch (err) {
      renderError(err.message || String(err));
    } finally {
      btn.disabled = false;
      label.textContent = "开始检测";
      spinner.hidden = true;
      updateSubmit();
    }
  });

  // ===== Render =====
  function renderResult(d) {
    $("result").hidden = false;

    // Verdict card
    const verdict = $("verdict");
    verdict.className = "verdict " + d.suggestion;
    $("verdictLabel").textContent = d.suggestion.toUpperCase();
    $("verdictSuggestion").textContent =
      d.suggestion === "pass"   ? "内容正常,可直接放行" :
      d.suggestion === "review" ? "存在风险,建议人工复核" :
      d.suggestion === "block"  ? "高风险内容,建议直接拦截" : "";

    // Scores
    setBar("nsfwBar",   "nsfwScoreText",   d.nsfw_score);
    setBar("normalBar", "normalScoreText", d.normal_score);
    setBar("confBar",   "confText",        d.confidence);

    // Meta
    setMeta("riskLevel", d.risk_level, d.risk_level);
    setMeta("labelVal",  d.label,      d.label);
    setMeta("isNsfw",    String(d.is_nsfw), d.is_nsfw ? "nsfw" : "normal");
    $("inferMs").textContent = d.inference_time_ms + " ms";

    // Reason
    $("reasonText").textContent = d.reason || "—";

    // Raw
    $("rawJson").textContent = JSON.stringify(d, null, 2);
  }

  function setBar(barId, textId, score) {
    const s = Number(score) || 0;
    $(barId).style.width = (s * 100).toFixed(1) + "%";
    $(textId).textContent = s.toFixed(3);
  }

  function setMeta(id, text, cls) {
    const el = $(id);
    el.textContent = text;
    el.className = "meta-val " + (cls || "");
  }

  function renderError(msg) {
    $("errorBox").hidden = false;
    $("errorText").textContent = msg;
  }
})();
