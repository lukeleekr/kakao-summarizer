'use strict';

const $ = (id) => document.getElementById(id);
const api = () => window.pywebview.api;

const state = {
  file: null,
  dateFrom: '',
  dateTo: '',
  totalParsed: 0,
  dateMatched: 0,
  provider: 'deepseek',
  model: 'deepseek-reasoner',
  customPrompt: '',
  promptMode: 'append',
  outputDir: './output/',
  apiKey: '',
  lastPath: null,
};

const MODELS = {
  deepseek: ['deepseek-reasoner', 'deepseek-chat'],
  anthropic: ['claude-haiku-4-5-20251001', 'claude-sonnet-4-5', 'claude-opus-4-6'],
  ollama: ['qwen3.5:35b', 'gemma3:27b'],
};

let previewTimer = null;
let toastTimer = null;
let elapsedTimer = null;

function populateModels(provider, preferredModel = null) {
  const models = MODELS[provider] || [];
  const select = $('model');
  select.innerHTML = '';

  for (const model of models) {
    const option = document.createElement('option');
    option.value = model;
    option.textContent = model;
    select.appendChild(option);
  }

  const selectedModel = preferredModel && models.includes(preferredModel)
    ? preferredModel
    : (models[0] || '');
  select.value = selectedModel;
  state.model = selectedModel;
}

function setModels(provider, models, preferredModel = null) {
  MODELS[provider] = models.length ? models : MODELS[provider] || [];
  populateModels(provider, preferredModel);
}

function updateRunEnabled() {
  const isReady = Boolean(
    state.file &&
    state.dateFrom &&
    state.dateTo &&
    state.dateFrom <= state.dateTo &&
    state.dateMatched > 0
  );
  $('run-btn').disabled = !isReady;
}

function toast(message) {
  const node = $('toast');
  node.textContent = message;
  node.classList.remove('hidden');
  node.onclick = () => node.classList.add('hidden');
  window.clearTimeout(toastTimer);
  toastTimer = window.setTimeout(() => {
    node.classList.add('hidden');
  }, 5000);
}

function showView(name) {
  for (const view of ['form', 'progress', 'done']) {
    $(`${view}-view`).classList.toggle('hidden', view !== name);
  }
}

async function waitForPywebview() {
  while (!window.pywebview || !window.pywebview.api) {
    await new Promise((resolve) => window.setTimeout(resolve, 50));
  }
}

async function refreshOllamaModels(preferredModel = null) {
  const res = await api().list_ollama_models();
  if (!res.ok) {
    toast(res.error || 'Could not load Ollama models');
    return;
  }

  const models = res.data && Array.isArray(res.data.models) ? res.data.models : [];
  setModels('ollama', models, preferredModel || state.model);

  if (res.data.fallback) {
    toast('Ollama unreachable - showing defaults');
  }
}

async function maybePreview() {
  state.totalParsed = 0;
  state.dateMatched = 0;
  $('preview-card').classList.add('hidden');
  updateRunEnabled();

  if (!state.file || !state.dateFrom || !state.dateTo) {
    return;
  }
  if (state.dateFrom > state.dateTo) {
    toast('From date must be on or before To date');
    return;
  }

  window.clearTimeout(previewTimer);
  previewTimer = window.setTimeout(runPreview, 300);
}

async function runPreview() {
  const res = await api().parse_preview(state.file, state.dateFrom, state.dateTo);
  if (!res.ok) {
    toast(res.error || 'Preview failed');
    return;
  }

  const data = res.data || {};
  state.totalParsed = data.total_parsed || 0;
  state.dateMatched = data.date_matched || 0;

  $('preview-room').textContent = data.room_name || '';
  $('preview-matched').textContent = String(state.dateMatched);
  $('preview-total').textContent = String(state.totalParsed);
  $('preview-first').textContent = data.first_sample || '-';
  $('preview-last').textContent = data.last_sample || '-';
  $('preview-card').classList.remove('hidden');
  updateRunEnabled();
}

async function doRun() {
  await api().save_settings({
    provider: state.provider,
    model: state.model,
    output_dir: state.outputDir,
    prompt_mode: state.promptMode,
  });

  showView('progress');
  $('progress-stage').textContent = 'Starting...';
  $('progress-message').textContent = '';
  $('elapsed').textContent = '0s';
  window.clearInterval(elapsedTimer);

  const start = Date.now();
  elapsedTimer = window.setInterval(() => {
    $('elapsed').textContent = `${Math.floor((Date.now() - start) / 1000)}s`;
  }, 1000);

  let res;
  try {
    res = await api().run({
      file: state.file,
      date_from: state.dateFrom,
      date_to: state.dateTo,
      provider: state.provider,
      model: state.model,
      output_dir: state.outputDir,
      custom_prompt: state.customPrompt,
      prompt_mode: state.promptMode,
      api_key: state.apiKey,
    });
  } catch (err) {
    res = {
      ok: false,
      error: `Unexpected error: ${err && err.message ? err.message : err}`,
    };
  }

  window.clearInterval(elapsedTimer);

  if (res.ok) {
    state.lastPath = res.data.html_path;
    $('done-path').textContent = res.data.html_path;
    showView('done');
    return;
  }

  showView('form');
  toast(res.error || 'Run failed');
  if (/api.key/i.test(res.error || '') || /DEEPSEEK_API_KEY|ANTHROPIC_API_KEY/.test(res.error || '')) {
    $('api-key-row').classList.remove('hidden');
    $('api-key').focus();
  }
}

async function runPicker(action, onSuccess, ignoreCancelled = true) {
  const res = await action();
  if (res.ok) {
    await onSuccess(res.data || {});
    return;
  }

  if (!ignoreCancelled || res.error !== 'Cancelled') {
    toast(res.error || 'Action failed');
  }
}

async function safeAction(action) {
  const res = await action();
  if (!res.ok) {
    toast(res.error || 'Action failed');
  }
}

function bindEvents() {
  $('pick-file-btn').onclick = async () => {
    await runPicker(
      () => api().pick_file(),
      async (data) => {
        state.file = data.path;
        $('file-chip').textContent = state.file.split('/').pop();
        $('file-chip').classList.remove('chip-muted');
        await maybePreview();
      }
    );
  };

  $('pick-folder-btn').onclick = async () => {
    await runPicker(
      () => api().pick_folder($('output-dir').value),
      (data) => {
        state.outputDir = data.path;
        $('output-dir').value = data.path;
      }
    );
  };

  $('date-from').onchange = async (event) => {
    state.dateFrom = event.target.value;
    await maybePreview();
  };

  $('date-to').onchange = async (event) => {
    state.dateTo = event.target.value;
    await maybePreview();
  };

  $('provider').onchange = async (event) => {
    state.provider = event.target.value;
    populateModels(state.provider);
    if (state.provider === 'ollama') {
      await refreshOllamaModels();
    }
    updateRunEnabled();
  };

  $('model').onchange = (event) => {
    state.model = event.target.value;
  };

  for (const radio of document.querySelectorAll('input[name=prompt-mode]')) {
    radio.onchange = (event) => {
      state.promptMode = event.target.value;
    };
  }

  $('custom-prompt').oninput = (event) => {
    state.customPrompt = event.target.value;
  };

  $('output-dir').onchange = (event) => {
    state.outputDir = event.target.value;
  };

  $('api-key').oninput = (event) => {
    state.apiKey = event.target.value;
  };

  $('run-btn').onclick = () => doRun();
  $('cancel-btn').onclick = () => safeAction(() => api().cancel());
  $('open-html-btn').onclick = () => safeAction(() => api().open_html(state.lastPath));
  $('reveal-btn').onclick = () => safeAction(() => api().reveal(state.lastPath));
  $('back-btn').onclick = () => showView('form');
}

async function init() {
  await waitForPywebview();
  bindEvents();

  const res = await api().load_settings();
  if (!res.ok) {
    toast(res.error || 'Could not load saved settings');
    populateModels(state.provider);
    return;
  }

  const saved = res.data || {};
  state.provider = saved.provider || state.provider;
  state.outputDir = saved.output_dir || state.outputDir;
  state.promptMode = saved.prompt_mode || state.promptMode;

  $('provider').value = state.provider;
  populateModels(state.provider, saved.model || state.model);
  if (state.provider === 'ollama') {
    await refreshOllamaModels(saved.model || state.model);
  }

  $('output-dir').value = state.outputDir;

  const selectedPromptMode = document.querySelector(
    `input[name="prompt-mode"][value="${state.promptMode}"]`
  );
  if (selectedPromptMode) {
    selectedPromptMode.checked = true;
  }

  updateRunEnabled();
}

window.onProgress = (event) => {
  const stageLabels = {
    loading: 'Reading file...',
    preprocessing: 'Preprocessing...',
    summarizing: 'Summarizing...',
    rendering: 'Rendering HTML...',
    done: 'Done',
  };

  $('progress-stage').textContent = stageLabels[event.stage] || event.stage || 'Working...';
  $('progress-message').textContent = event.message || '';
};

init();
