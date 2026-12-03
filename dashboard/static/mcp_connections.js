(() => {
  "use strict";
  for (const scope of document.querySelectorAll("[data-mcp-scope]")) {
    const ids = scope.querySelector("[data-mcp-ids]");
    const filter = scope.querySelector("[data-mcp-filter]");
    const count = scope.querySelector("[data-mcp-count]");
    const rows = Array.from(scope.querySelectorAll("[data-mcp-row]"));
    const checkboxes = rows.map(row => row.querySelector("[data-mcp-id]"));
    const selected = () => new Set(ids.value.split(/[,\s]+/).filter(Boolean));
    const sync = () => {
      const values = selected();
      for (const checkbox of checkboxes) checkbox.checked = values.has(checkbox.dataset.mcpId);
      count.textContent = `${values.size.toLocaleString()} selected`;
    };
    const write = values => { ids.value = Array.from(values).join(", "); sync(); };
    for (const checkbox of checkboxes) {
      checkbox.disabled = false;
      checkbox.addEventListener("change", () => {
        const values = selected();
        if (checkbox.checked) values.add(checkbox.dataset.mcpId);
        else values.delete(checkbox.dataset.mcpId);
        write(values);
      });
    }
    filter.addEventListener("input", () => {
      const query = filter.value.trim().toLowerCase();
      for (const row of rows) row.hidden = !row.textContent.toLowerCase().includes(query);
    });
    ids.addEventListener("input", sync);
    scope.querySelector("[data-mcp-clear]").addEventListener("click", () => write(new Set()));
    const selectShown = scope.querySelector("[data-mcp-select-shown]");
    if (selectShown) selectShown.addEventListener("click", () => {
      const values = selected();
      rows.forEach((row, i) => { if (!row.hidden) values.add(checkboxes[i].dataset.mcpId); });
      write(values);
    });
    sync();
  }
  for (const button of document.querySelectorAll("[data-mcp-copy]")) {
    button.addEventListener("click", async () => {
      const input = document.getElementById(button.dataset.mcpCopy);
      const status = button.closest("section").querySelector("[data-mcp-copy-status]");
      input.focus();
      input.select();
      try {
        await navigator.clipboard.writeText(input.value);
        status.textContent = "Copied.";
      } catch {
        status.textContent = "Selected. Use your device's copy command.";
      }
    });
  }
})();
