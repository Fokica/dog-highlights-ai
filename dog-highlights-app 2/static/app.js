const form = document.getElementById('upload-form');
const fileInput = document.getElementById('video-input');
const fileLabel = document.getElementById('file-label');
const statusBox = document.getElementById('status-box');
const healthStatus = document.getElementById('health-status');
const resultsWrap = document.getElementById('results');
const segmentsGrid = document.getElementById('segments-grid');
const storyText = document.getElementById('story-text');
const captionsList = document.getElementById('captions-list');
const insightSummary = document.getElementById('insight-summary');
const insightRecommendation = document.getElementById('insight-recommendation');
const insightBullets = document.getElementById('insight-bullets');
const metaLine = document.getElementById('meta-line');
const modeBadge = document.getElementById('mode-badge');
const resetButton = document.getElementById('reset-button');
const videoPreviewWrap = document.getElementById('video-preview-wrap');
const videoPreview = document.getElementById('video-preview');

fileInput?.addEventListener('change', () => {
  const file = fileInput.files?.[0];
  fileLabel.textContent = file ? file.name : 'Choose a video file';
  if (file) {
    videoPreview.src = URL.createObjectURL(file);
    videoPreviewWrap.classList.remove('hidden');
  }
});

resetButton?.addEventListener('click', () => {
  form.reset();
  fileLabel.textContent = 'Choose a video file';
  statusBox.textContent = 'Ready.';
  resultsWrap.classList.add('hidden');
  videoPreviewWrap.classList.add('hidden');
  videoPreview.removeAttribute('src');
  videoPreview.load();
});

async function loadHealth() {
  try {
    const res = await fetch('/api/health');
    const data = await res.json();
    healthStatus.innerHTML = `
      <div><strong>OpenAI:</strong> ${data.openai_configured ? 'configured' : 'not configured (mock text mode)'}</div>
      <div><strong>Supabase:</strong> ${data.supabase_configured ? 'configured' : 'not configured (no cloud save)'}</div>
      <div><strong>Server time:</strong> ${new Date(data.timestamp).toLocaleString()}</div>
    `;
  } catch (e) {
    healthStatus.textContent = 'Could not reach backend.';
  }
}
loadHealth();

form?.addEventListener('submit', async (event) => {
  event.preventDefault();
  const file = fileInput.files?.[0];
  if (!file) {
    statusBox.textContent = 'Please choose a video file first.';
    return;
  }

  const formData = new FormData();
  formData.append('video', file);
  formData.append('prompt', document.getElementById('prompt-input').value || 'Find the funniest dog moments.');

  statusBox.textContent = 'Uploading video and analyzing scenes…';
  resultsWrap.classList.add('hidden');

  try {
    const res = await fetch('/api/analyze', {
      method: 'POST',
      body: formData,
    });
    const data = await res.json();

    if (!res.ok || !data.ok) {
      throw new Error(data.detail || 'Analysis failed');
    }

    renderResults(data);
    statusBox.textContent = data.mode === 'openai_live'
      ? 'Analysis complete. OpenAI captions generated and live mode used.'
      : 'Analysis complete. Real scene detection ran, with mock text fallback.';
  } catch (error) {
    statusBox.textContent = `Error: ${error.message}`;
  }
});

function renderResults(data) {
  const { analysis, mode, saved_to_supabase } = data;
  segmentsGrid.innerHTML = '';
  captionsList.innerHTML = '';
  insightBullets.innerHTML = '';

  analysis.segments.forEach((segment) => {
    const card = document.createElement('article');
    card.className = 'segment-card';
    card.innerHTML = `
      <div class="segment-top">
        <div>
          <div><strong>${segment.start}–${segment.end}</strong></div>
          <div class="subtle">Score ${segment.score}</div>
        </div>
        <span class="emotion ${segment.emotion}">${segment.emotion}</span>
      </div>
      <p>${segment.description}</p>
    `;
    segmentsGrid.appendChild(card);
  });

  (analysis.captions || []).forEach((caption) => {
    const item = document.createElement('div');
    item.textContent = caption;
    captionsList.appendChild(item);
  });

  (analysis.insights?.bullets || []).forEach((bullet) => {
    const li = document.createElement('li');
    li.textContent = bullet;
    insightBullets.appendChild(li);
  });

  storyText.textContent = analysis.story || '—';
  insightSummary.textContent = analysis.insights?.summary || '—';
  insightRecommendation.textContent = analysis.insights?.recommendation || '—';
  metaLine.textContent = `${analysis.file_name} · ${analysis.duration_label} · ${saved_to_supabase ? 'saved to Supabase' : 'not saved to Supabase'}`;
  modeBadge.textContent = mode === 'openai_live' ? 'OpenAI live mode' : 'Mock text mode';

  resultsWrap.classList.remove('hidden');
}

document.querySelectorAll('.tab').forEach((tab) => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach((t) => t.classList.remove('active'));
    document.querySelectorAll('.tab-panel').forEach((p) => p.classList.remove('active'));
    tab.classList.add('active');
    document.getElementById(`panel-${tab.dataset.tab}`).classList.add('active');
  });
});
