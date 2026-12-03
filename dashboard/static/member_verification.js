const verificationForm = document.querySelector("[data-verification-form]");

if (verificationForm) {
  const form = verificationForm;
  const guide = form.querySelector("[data-guide-list]");
  const template = form.querySelector("[data-guide-template]");
  const addButton = form.querySelector("[data-guide-add]");
  const guideCount = form.querySelector("[data-guide-count]");
  const limit = Number(form.dataset.guideLimit);
  const rows = () => Array.from(guide.querySelectorAll("[data-guide-row]"));
  const selectedName = (select, fallback) => select.value ? select.selectedOptions[0]?.dataset.name || fallback : fallback;
  const { unicodeEmojiChoices, serverEmojiMarkup, serverEmojiUrl } = discordEmoji;
  const colorInput = form.elements.guide_color;
  const swatch = form.querySelector("[data-color-swatch]");
  const embed = form.querySelector("[data-guide-embed]");
  const imageInput = form.elements.guide_image;
  const removeImage = form.elements.remove_guide_image;
  const imagePreview = form.querySelector("[data-guide-image-preview]");
  const imageStatus = form.querySelector("#verification-image-status");
  let draftImageUrl;
  const channelDialog = document.querySelector("[data-channel-dialog]");
  const channelSearch = channelDialog.querySelector("[data-dialog-search]");
  const channelResults = channelDialog.querySelector("[data-channel-results]");
  const emojiDialog = document.querySelector("[data-emoji-dialog]");
  const emojiSearch = emojiDialog.querySelector("[data-dialog-search]");
  const emojiResults = emojiDialog.querySelector("[data-emoji-results]");
  const emojiStatus = emojiDialog.querySelector("[data-emoji-status]");
  const serverEmojis = JSON.parse(document.querySelector("#verification-emoji-data").textContent).filter(
    ({ id, name }) => /^\d{17,20}$/.test(id) && /^[a-zA-Z0-9_]+$/.test(name),
  );
  let channelField;
  let emojiTarget;

  function emojiImage(emoji) {
    const image = document.createElement("img");
    image.src = serverEmojiUrl(emoji);
    image.alt = `:${emoji.name}:`;
    image.loading = "lazy";
    return image;
  }

  function renderPreviewText(element, text) {
    const parts = [];
    let offset = 0;
    for (const match of text.matchAll(/<(a?):([a-zA-Z0-9_]+):(\d{17,20})>/g)) {
      parts.push(text.slice(offset, match.index), emojiImage({ animated: Boolean(match[1]), name: match[2], id: match[3] }));
      offset = match.index + match[0].length;
    }
    element.replaceChildren(...parts, text.slice(offset));
  }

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
    renderPreviewText(form.querySelector("[data-ticket-preview]"), render(fields.ticket_message.value));
    renderPreviewText(form.querySelector("[data-welcome-preview]"), render(fields.welcome_message.value));
    form.querySelector("[data-welcome-channel]").textContent = selectedName(fields.welcome_channel, "Welcome channel");
    renderPreviewText(form.querySelector("[data-guide-heading]"), fields.guide_heading.value);
    const items = rows().flatMap((row) => {
      const channel = row.querySelector("select");
      if (!channel.value) return [];
      const item = document.createElement("li");
      const description = row.querySelector("input").value.trim();
      renderPreviewText(item, selectedName(channel, "Unavailable channel") + (description ? " — " + description : ""));
      return [item];
    });
    form.querySelector("[data-guide-preview]").replaceChildren(...items);
  }

  function updateColor() {
    const value = colorInput.value;
    if (!/^#[0-9a-f]{6}$/i.test(value)) return;
    swatch.value = value.toLowerCase();
    embed.style.borderInlineStartColor = value;
  }

  function updateImagePreview() {
    const file = imageInput.files[0];
    const oversized = file && file.size > Number(imageInput.dataset.maxBytes);
    const error = oversized ? "The image is too large. Choose a smaller file." : "";
    imageInput.setCustomValidity(error);
    imageStatus.textContent = error;
    imageStatus.hidden = !error;
    const previousUrl = draftImageUrl;
    draftImageUrl = file && !oversized ? URL.createObjectURL(file) : undefined;
    const source = draftImageUrl || (removeImage?.checked ? "" : imagePreview.dataset.savedSrc);
    if (source) {
      if (imagePreview.getAttribute("src") !== source) imagePreview.setAttribute("src", source);
    } else {
      imagePreview.removeAttribute("src");
    }
    imagePreview.hidden = !source;
    if (previousUrl) URL.revokeObjectURL(previousUrl);
  }

  function updateChannel(field) {
    const select = field.querySelector("select");
    const button = field.querySelector("[data-channel-open]");
    const summary = select.selectedOptions[0]?.textContent.trim() || "Choose a channel";
    button.querySelector("[data-channel-value]").textContent = summary;
    button.setAttribute("aria-label", `${button.dataset.label}: ${summary}`);
    select.hidden = true;
    button.hidden = false;
  }

  function resultButton(container, text, select) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = text;
    button.addEventListener("click", select);
    container.append(button);
    return button;
  }

  function renderChannels() {
    const select = channelField.querySelector("select");
    const query = channelSearch.value.trim().toLocaleLowerCase().replace(/^#/, "");
    channelResults.replaceChildren();
    for (const option of select.options) {
      if (!option.value && (query || !select.value)) continue;
      const text = option.value ? option.textContent.trim() : "Clear selection";
      if (!text.toLocaleLowerCase().includes(query)) continue;
      const result = resultButton(channelResults, text, () => {
        select.value = option.value;
        updateChannel(channelField);
        preview();
        channelDialog.close();
      });
      result.setAttribute("aria-pressed", String(option.value === select.value));
    }
    if (!channelResults.childElementCount) channelResults.textContent = "No matching channels.";
  }

  function insertEmoji(value) {
    const start = emojiTarget.selectionStart;
    const end = emojiTarget.selectionEnd;
    if (emojiTarget.value.length - (end - start) + value.length > emojiTarget.maxLength) {
      emojiStatus.textContent = "This field is too long for that emoji. Shorten the text and try again.";
      return;
    }
    emojiTarget.setRangeText(value, start, end, "end");
    emojiDialog.close();
    emojiTarget.focus();
    preview();
  }

  function renderEmojis() {
    const query = emojiSearch.value.trim().toLocaleLowerCase().replace(/^:|:$/g, "");
    emojiResults.replaceChildren();
    for (const [emoji, name, category] of unicodeEmojiChoices) {
      if (!`${emoji} ${name} ${category}`.toLocaleLowerCase().includes(query)) continue;
      const button = resultButton(emojiResults, emoji, () => insertEmoji(emoji));
      button.setAttribute("aria-label", name);
      button.title = name;
    }
    for (const emoji of serverEmojis) {
      if (!`${emoji.name} ${emoji.id} server`.toLocaleLowerCase().includes(query)) continue;
      const button = resultButton(emojiResults, "", () => insertEmoji(serverEmojiMarkup(emoji)));
      button.setAttribute("aria-label", `:${emoji.name}:`);
      button.title = `:${emoji.name}:`;
      button.append(emojiImage(emoji));
    }
    emojiStatus.textContent = emojiResults.childElementCount ? "" : "No matching emoji.";
  }

  function enhanceFields(container) {
    container.querySelectorAll("[data-channel-field]").forEach(updateChannel);
    container.querySelectorAll("[data-emoji-open]").forEach((button) => { button.hidden = false; });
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
    enhanceFields(guide.lastElementChild);
    updateRows();
    guide.lastElementChild.querySelector("[data-channel-open]").focus();
  });

  guide.addEventListener("click", (event) => {
    const button = event.target.closest("[data-guide-move], [data-guide-remove]");
    if (!button) return;
    const row = button.closest("[data-guide-row]");
    if (button.hasAttribute("data-guide-remove")) {
      const next = row.nextElementSibling || row.previousElementSibling;
      row.remove();
      updateRows();
      (next?.querySelector("[data-channel-open]") || addButton).focus();
    } else {
      const direction = Number(button.dataset.guideMove);
      if (direction < 0 && row.previousElementSibling) {
        guide.insertBefore(row, row.previousElementSibling);
      } else if (direction > 0 && row.nextElementSibling) {
        guide.insertBefore(row.nextElementSibling, row);
      }
      updateRows();
      (button.disabled ? row.querySelector("[data-channel-open]") : button).focus();
    }
  });

  form.addEventListener("click", (event) => {
    const channelButton = event.target.closest("[data-channel-open]");
    if (channelButton) {
      channelField = channelButton.closest("[data-channel-field]");
      channelSearch.value = "";
      renderChannels();
      channelDialog.showModal();
      channelSearch.focus();
    }
    const emojiButton = event.target.closest("[data-emoji-open]");
    if (emojiButton) {
      emojiTarget = emojiButton.closest("[data-emoji-field]").querySelector("[data-emoji-target]");
      emojiSearch.value = "";
      renderEmojis();
      emojiDialog.showModal();
      emojiSearch.focus();
    }
  });

  for (const [dialog, search, results, render] of [
    [channelDialog, channelSearch, channelResults, renderChannels],
    [emojiDialog, emojiSearch, emojiResults, renderEmojis],
  ]) {
    dialog.querySelector("[data-dialog-close]").addEventListener("click", () => dialog.close());
    search.addEventListener("input", render);
    search.addEventListener("keydown", (event) => {
      if (event.key !== "ArrowDown") return;
      event.preventDefault();
      results.querySelector("button")?.focus();
    });
  }

  swatch.addEventListener("input", () => {
    colorInput.value = swatch.value;
    updateColor();
  });
  colorInput.addEventListener("input", updateColor);
  imageInput.addEventListener("change", () => {
    if (imageInput.files.length && removeImage) removeImage.checked = false;
    updateImagePreview();
  });
  removeImage?.addEventListener("change", () => {
    if (removeImage.checked) imageInput.value = "";
    updateImagePreview();
  });
  imagePreview.addEventListener("error", () => {
    imagePreview.hidden = true;
    imageStatus.textContent = "This image could not be previewed. Choose another image.";
    imageStatus.hidden = false;
  });
  swatch.value = form.dataset.defaultColor;
  swatch.hidden = false;
  enhanceFields(form);
  updateColor();

  form.addEventListener("input", preview);
  updateRows();
}
