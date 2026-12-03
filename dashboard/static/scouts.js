(() => {
  document.querySelectorAll('[data-add-question]').forEach(button => {
    button.hidden = !button.closest('[data-form-builder]').querySelector('[data-extra-question][hidden]');
    button.addEventListener('click', () => {
      const row = button.closest('[data-form-builder]').querySelector('[data-extra-question][hidden]');
      if (!row) return;
      row.hidden = false;
      row.querySelector('input[type=checkbox]').checked = true;
      row.querySelector('input[maxlength="45"]').focus();
      if (!button.closest('[data-form-builder]').querySelector('[data-extra-question][hidden]')) button.hidden = true;
    });
  });
  document.querySelectorAll('[data-picker-search]').forEach(input => input.addEventListener('input', () => {
    input.parentElement.querySelectorAll('.scout-picker-options label').forEach(label => { label.hidden = !label.textContent.toLowerCase().includes(input.value.toLowerCase()); });
  }));
  document.querySelectorAll('[data-record-search]').forEach(input => {
    let timer, controller;
    input.addEventListener('input', () => {
      clearTimeout(timer);
      controller?.abort();
      controller = new AbortController();
      const signal = controller.signal;
      const status = input.parentElement.querySelector('[data-record-search-status]');
      timer = setTimeout(async () => {
        const select = input.parentElement.querySelector('[data-record-select]');
        status.textContent = 'Searching records…';
        try {
          const rows = await dashboardJSON('/scouts/api/records?q=' + encodeURIComponent(input.value), {signal});
          if (signal.aborted) return;
          if (!Array.isArray(rows) || !rows.every(row => typeof row?.name === 'string' && typeof row.value === 'string')) {
            throw new Error('Invalid record list');
          }
          const old = select.selectedOptions[0];
          select.replaceChildren(new Option('New standalone entry', ''));
          if (old && old.value && !rows.some(r => r.value === old.value)) select.add(new Option(old.textContent, old.value, true, true));
          rows.forEach(row => select.add(new Option(row.name, row.value, false, old && old.value === row.value)));
          status.textContent = rows.length ? '' : 'No matching records.';
        } catch (error) {
          if (!signal.aborted) status.textContent = 'Could not search records. Your selection is saved in this form. Edit the search to try again.';
        }
      }, 300);
    });
  });
})();
