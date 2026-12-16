// Record or pick a voice note, send it to /api/ask, show transcript and answer.
const $ = (id) => document.getElementById(id);

let recorder = null;
let chunks = [];
let audioBlob = null;
let audioName = "voice-note.webm";
let timerHandle = null;
let lastResponseId = null;

function setStatus(text, isError = false) {
  $("status").textContent = text;
  $("status").classList.toggle("error", isError);
}

function setAudio(blob, name) {
  audioBlob = blob;
  audioName = name;
  $("player").src = URL.createObjectURL(blob);
  $("player").hidden = false;
  $("fileName").textContent = `${name} · ${(blob.size / 1024).toFixed(0)} KB`;
  $("askBtn").disabled = false;
}

function pickMimeType() {
  // Chrome and Firefox record webm/opus, Safari records mp4/aac.
  const options = ["audio/webm;codecs=opus", "audio/webm", "audio/mp4", "audio/ogg;codecs=opus"];
  return options.find((t) => window.MediaRecorder && MediaRecorder.isTypeSupported(t)) || "";
}

async function toggleRecording() {
  if (recorder && recorder.state === "recording") {
    recorder.stop();
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const mimeType = pickMimeType();
    recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);
    chunks = [];
    recorder.ondataavailable = (e) => e.data.size && chunks.push(e.data);
    recorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      clearInterval(timerHandle);
      const type = (recorder.mimeType || "audio/webm").split(";")[0];
      const ext = type.includes("mp4") ? "m4a" : type.includes("ogg") ? "ogg" : "webm";
      setAudio(new Blob(chunks, { type }), `voice-note.${ext}`);
      $("recordBtn").textContent = "● Record again";
      setStatus("Recorded. Press Ask Astra.");
    };
    recorder.start();
    const started = Date.now();
    timerHandle = setInterval(() => {
      const s = Math.floor((Date.now() - started) / 1000);
      $("timer").textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`;
    }, 250);
    $("recordBtn").textContent = "■ Stop";
    setStatus("Recording… press Stop when you're done.");
  } catch (err) {
    setStatus(`Microphone not available: ${err.message}`, true);
  }
}

async function postJSON(url, body) {
  const res = await fetch(url, body);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.detail || `Request failed (${res.status})`);
  return data;
}

async function ask() {
  if (!audioBlob) return;
  const form = new FormData();
  form.append("audio", audioBlob, audioName);
  const q = $("question").value.trim();
  if (q) form.append("question", q);

  $("askBtn").disabled = true;
  setStatus("Astra is listening…");
  try {
    const data = await postJSON("/api/ask", { method: "POST", body: form });
    lastResponseId = data.response_id;
    $("transcript").textContent = data.transcript || "(no transcript returned)";
    $("language").textContent = data.language ? `Language: ${data.language}` : "";
    $("answer").textContent = data.answer;
    $("thread").innerHTML = "";
    $("result").hidden = false;
    setStatus("");
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    $("askBtn").disabled = false;
  }
}

async function followUp() {
  const q = $("followUp").value.trim();
  if (!q || !lastResponseId) return;
  $("followBtn").disabled = true;
  setStatus("Thinking…");
  try {
    const data = await postJSON("/api/follow-up", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ previous_response_id: lastResponseId, question: q }),
    });
    lastResponseId = data.response_id;
    const item = document.createElement("div");
    item.className = "turn";
    item.innerHTML = "<p class='you'></p><p class='bot'></p>";
    item.querySelector(".you").textContent = `You: ${q}`;
    item.querySelector(".bot").textContent = data.answer;
    $("thread").appendChild(item);
    $("followUp").value = "";
    setStatus("");
  } catch (err) {
    setStatus(err.message, true);
  } finally {
    $("followBtn").disabled = false;
  }
}

$("recordBtn").addEventListener("click", toggleRecording);
$("fileInput").addEventListener("change", (e) => {
  const file = e.target.files[0];
  if (file) setAudio(file, file.name);
});
$("askBtn").addEventListener("click", ask);
$("followBtn").addEventListener("click", followUp);
$("followUp").addEventListener("keydown", (e) => e.key === "Enter" && followUp());
