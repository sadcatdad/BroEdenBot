const discordEmoji = (() => {
  const unicodeEmojiChoices = [
    ["😀", "grinning happy smile", "Faces"], ["😃", "smile happy", "Faces"], ["😄", "smile laugh", "Faces"],
    ["😁", "beam grin", "Faces"], ["😂", "joy tears laugh", "Faces"], ["🤣", "rolling laugh", "Faces"],
    ["😊", "blush happy", "Faces"], ["😍", "heart eyes love", "Faces"], ["🥰", "hearts love", "Faces"],
    ["😎", "cool sunglasses", "Faces"], ["🤔", "thinking", "Faces"], ["🫡", "salute", "Faces"],
    ["😭", "cry sob", "Faces"], ["😡", "angry", "Faces"], ["🥳", "party celebrate", "Faces"],
    ["🤯", "mind blown", "Faces"], ["😇", "angel", "Faces"], ["🤩", "star eyes", "Faces"],
    ["👍", "thumbs up yes", "People"], ["👎", "thumbs down no", "People"], ["👏", "clap applause", "People"],
    ["🙌", "raised hands celebrate", "People"], ["🙏", "pray please thanks", "People"], ["👋", "wave hello", "People"],
    ["👉", "point right", "People"], ["💪", "strong muscle", "People"], ["🤝", "handshake", "People"],
    ["🫶", "heart hands", "People"], ["👀", "eyes look", "People"], ["🧠", "brain", "People"],
    ["❤️", "red heart love", "Symbols"], ["🩷", "pink heart", "Symbols"], ["🧡", "orange heart", "Symbols"],
    ["💛", "yellow heart", "Symbols"], ["💚", "green heart", "Symbols"], ["💙", "blue heart", "Symbols"],
    ["💜", "purple heart", "Symbols"], ["🖤", "black heart", "Symbols"], ["✅", "check yes done", "Symbols"],
    ["❌", "cross no", "Symbols"], ["⚠️", "warning", "Symbols"], ["❗", "exclamation", "Symbols"],
    ["❓", "question", "Symbols"], ["💯", "hundred", "Symbols"], ["♻️", "recycle refresh", "Symbols"],
    ["✨", "sparkles", "Nature"], ["🔥", "fire", "Nature"], ["🌈", "rainbow", "Nature"],
    ["⭐", "star", "Nature"], ["🌟", "glowing star", "Nature"], ["☀️", "sun", "Nature"],
    ["🌙", "moon", "Nature"], ["🌸", "flower", "Nature"], ["🍀", "clover lucky", "Nature"],
    ["🐸", "frog", "Nature"], ["🐶", "dog", "Nature"], ["🐱", "cat", "Nature"],
    ["🎉", "party popper celebrate", "Activities"], ["🎊", "confetti", "Activities"], ["🎁", "gift reward", "Activities"],
    ["🏆", "trophy winner", "Activities"], ["🥇", "gold medal first", "Activities"], ["🎮", "game controller", "Activities"],
    ["🎵", "music", "Activities"], ["🎨", "art", "Activities"], ["⚽", "soccer ball", "Activities"],
    ["🔔", "bell reminder notification", "Objects"], ["📣", "megaphone announce", "Objects"], ["📌", "pin", "Objects"],
    ["🔗", "link", "Objects"], ["🛡️", "shield safety", "Objects"], ["🔒", "lock private", "Objects"],
    ["💡", "idea light", "Objects"], ["📅", "calendar", "Objects"], ["⏰", "alarm time", "Objects"],
    ["💥", "boom bump explosion", "Objects"], ["🚀", "rocket launch", "Travel"], ["🌍", "world globe", "Travel"],
    ["🍕", "pizza", "Food"], ["🍔", "burger", "Food"], ["🍰", "cake", "Food"],
    ["☕", "coffee", "Food"], ["🍻", "beer cheers", "Food"], ["🍓", "strawberry", "Food"],
  ];

  function serverEmojiMarkup(emoji) {
    return `<${emoji.animated ? "a" : ""}:${emoji.name}:${emoji.id}>`;
  }

  function serverEmojiUrl(emoji) {
    const extension = emoji.animated ? "gif" : "webp";
    return `https://cdn.discordapp.com/emojis/${emoji.id}.${extension}?size=64&quality=lossless`;
  }

  return { unicodeEmojiChoices, serverEmojiMarkup, serverEmojiUrl };
})();
