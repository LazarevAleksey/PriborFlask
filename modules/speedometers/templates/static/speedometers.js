// modules/speedometers/templates/static/speedometers.js
// JS для модалок сверки (вынесен из шаблона)

let _verifyDevice = null;


function openVerifyModal(id, type_id, model, serial, year, kip, compatibleTypes, availableForReplace) {
  _verifyDevice = { id, type_id, model, serial, year, kip, compatibleTypes, availableForReplace };

  // Заполняем модалку «Сверка»
  document.getElementById('verify-device-id').value = id;
  document.getElementById('verify-model').value = model || '—';
  document.getElementById('verify-serial').value = serial || '—';
  document.getElementById('verify-year').value = year || '—';
  document.getElementById('verify-kip').value = kip || '—';
  document.getElementById('verify-return-url').value = window.location.pathname + window.location.search;

  // Заполняем select моделей в модалке расхождений (если он есть)
  const selModel = document.getElementById('mismatch-type-id');
  if (selModel) {
    selModel.innerHTML = '<option value="">— выберите —</option>';
    (compatibleTypes || []).forEach(t => {
      const opt = document.createElement('option');
      opt.value = t.id;
      opt.textContent = t.name;
      selModel.appendChild(opt);
    });
    if (type_id && !Array.from(selModel.options).some(o => o.value === type_id)) {
      const opt = document.createElement('option');
      opt.value = type_id;
      opt.textContent = model + ' (текущий)';
      selModel.appendChild(opt);
    }
  }

  document.getElementById('verify-modal').classList.add('open');
}

function showMismatchForm() {
  if (!_verifyDevice) return;
  document.getElementById('verify-modal').classList.remove('open');
  const d = _verifyDevice;

  // Заполняем readonly-атрибуты текущего прибора
  document.getElementById('mismatch-current-model').textContent = d.model || '—';
  document.getElementById('mismatch-current-serial').textContent = d.serial || '—';
  document.getElementById('mismatch-current-year').textContent = d.year || '—';
  document.getElementById('mismatch-current-kip').textContent = d.kip || '—';

  document.getElementById('mismatch-device-id').value = d.id;

  // Сценарий по умолчанию — «Данные не те»
  document.getElementById('scenario-data-radio').checked = true;
  updateScenario();

  // Заполняем select приборов для замены
  const selRepl = document.getElementById('mismatch-replacement-id');
  selRepl.innerHTML = '<option value="">— выберите —</option>';
  (d.availableForReplace || []).forEach(dev => {
    const opt = document.createElement('option');
    opt.value = dev.id;
    opt.textContent = `${dev.serial} — ${dev.location}`;
    selRepl.appendChild(opt);
  });
  const optManual = document.createElement('option');
  optManual.value = '__manual__';
  optManual.textContent = 'Другой (ввести вручную)';
  selRepl.appendChild(optManual);
  selRepl.value = '';

  // Скрываем ручной ввод
  document.getElementById('manual-field').style.display = 'none';
  document.getElementById('mismatch-serial-manual').value = '';

  // Заполняем поля правки данных
  document.getElementById('mismatch-year').value = d.year || '';
  document.getElementById('mismatch-kip').value = d.kip || '';

  // Чекбокс бирки — снят
  document.getElementById('mismatch-tag-unreadable').checked = false;

  // Комментарий — пустой
  document.getElementById('mismatch-comment').value = '';

  document.getElementById('mismatch-return-url').value = window.location.pathname + window.location.search;
  document.getElementById('mismatch-modal').classList.add('open');
}

function updateScenario() {
  const val = document.querySelector('input[name="scenario"]:checked').value;
  const replaceBlock = document.getElementById('scenario-replace-block');
  const dataBlock = document.getElementById('scenario-data-block');
  if (val === 'replace') {
    replaceBlock.style.display = 'block';
    dataBlock.style.display = 'none';
  } else {
    replaceBlock.style.display = 'none';
    dataBlock.style.display = 'block';
  }
}


function closeMismatchModal() {
  document.getElementById('mismatch-modal').classList.remove('open');
}


function closeVerifyModal() {
  document.getElementById('verify-modal').classList.remove('open');
}


document.addEventListener('change', function(e) {
  if (e.target && e.target.name === 'scenario') {
    updateScenario();
  }
  if (e.target && e.target.id === 'mismatch-replacement-id') {
    const manual = document.getElementById('manual-field');
    if (e.target.value === '__manual__') {
      manual.style.display = 'block';
      document.getElementById('mismatch-serial-manual').focus();
    } else {
      manual.style.display = 'none';
      document.getElementById('mismatch-serial-manual').value = '';
    }
  }
});