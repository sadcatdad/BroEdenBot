const verificationForm = document.querySelector("[data-verification-form]");

if (verificationForm) {
  const form = verificationForm;
  const guide = form.querySelector("[data-guide-list]");
  const template = form.querySelector("[data-guide-template]");
  const addButton = form.querySelector("[data-guide-add]");
  const guideCount = form.querySelector("[data-guide-count]");
  const limit = Number(form.dataset.guideLimit);
  const rows = () => Array.from(guide.querySelectorAll("[data-guide-row]"));
  const selectedName = (select, fallback) => select.selectedOptions[0]?.dataset.name || fallback;

  function preview() {
    const fields = form.elements;
    const grants = Array.from(form.querySelectorAll('[name="add_roles"]:checked'))
      .map((role) => "@" + role.labels[0].querySelector("span").textContent.trim());
    const values = {
      user: "@New Member",
      staff: "@Staff Member",
      role: grants[0] || "@Verified",
      roles: grants.join(", ") || "@Verified",
      welcome_role: selectedName(fields.welcome_role, "@Welcome Hug"),
    };
    const render = (message) => message.replace(/\{([a-zA-Z_][a-zA-Z_0-9]*)\}/g,
      (placeholder, key) => Object.hasOwn(values, key) ? values[key] : placeholder);
    form.querySelector("[data-ticket-preview]").textContent = render(fields.ticket_message.value);
    form.querySelector("[data-welcome-preview]").textContent = render(fields.welcome_message.value);
    form.querySelector("[data-welcome-channel]").textContent = selectedName(fields.welcome_channel, "Welcome channel");
    form.querySelector("[data-guide-heading]").textContent = fields.guide_heading.value;
    const items = rows().flatMap((row) => {
      const channel = row.querySelector("select");
      if (!channel.value) return [];
      const item = document.createElement("li");
      const description = row.querySelector("input").value.trim();
      item.textContent = selectedName(channel, "Unavailable channel") + (description ? " — " + description : "");
      return [item];
    });
    form.querySelector("[data-guide-preview]").replaceChildren(...items);
  }

  function updateRows() {
    const items = rows();
    items.forEach((row, index) => {
      row.querySelector('[data-guide-move="-1"]').disabled = index === 0;
      row.querySelector('[data-guide-move="1"]').disabled = index === items.length - 1;
    });
    addButton.disabled = items.length >= limit;
    guideCount.textContent = items.length + " of " + limit + " rows";
    preview();
  }

  for (const picker of form.querySelectorAll(".verification-picker")) {
    const search = picker.querySelector("[data-picker-search]");
    const options = Array.from(picker.querySelectorAll("[data-picker-option]"));
    search.addEventListener("input", () => {
      const query = search.value.toLocaleLowerCase().trim();
      for (const option of options) {
        option.hidden = !option.textContent.toLocaleLowerCase().includes(query);
      }
      picker.querySelector("[data-picker-empty]").hidden = !query || options.some((option) => !option.hidden);
    });
    picker.addEventListener("change", () => {
      picker.querySelector("[data-selected-count]").textContent =
        picker.querySelectorAll("input:checked").length + " selected";
    });
  }

  addButton.addEventListener("click", () => {
    if (rows().length >= limit) return;
    guide.append(template.content.cloneNode(true));
    updateRows();
    guide.lastElementChild.querySelector("select").focus();
  });

  guide.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (!button) return;
    const row = button.closest("[data-guide-row]");
    if (button.hasAttribute("data-guide-remove")) {
      const next = row.nextElementSibling || row.previousElementSibling;
      row.remove();
      updateRows();
      (next?.querySelector("select") || addButton).focus();
    } else {
      const direction = Number(button.dataset.guideMove);
      if (direction < 0 && row.previousElementSibling) {
        guide.insertBefore(row, row.previousElementSibling);
      } else if (direction > 0 && row.nextElementSibling) {
        guide.insertBefore(row.nextElementSibling, row);
      }
      updateRows();
      (button.disabled ? row.querySelector("select") : button).focus();
    }
  });

  form.addEventListener("input", preview);
  updateRows();
}
