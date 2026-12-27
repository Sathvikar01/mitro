// The words that a model would write. They are fixed, so that every picture is the same.
const ANSWERS = {
  en: "The Rabbit took a watch out of its waistcoat-pocket and looked at it. Alice had never seen a rabbit with a pocket, or with a watch, so she jumped up and ran after it.",
  kn: "ಮೊಲ ತನ್ನ ಸೊಂಟದ ಜೇಬಿನಿಂದ ಒಂದು ಗಡಿಯಾರವನ್ನು ತೆಗೆಯಿತು. ಆ ಗಡಿಯಾರವನ್ನು ನೋಡಿ ಆಲಿಸ್ ಆಶ್ಚರ್ಯಚಕಿತಳಾದಳು.",
  hi: "ख़रगोश ने अपनी जेब से एक घड़ी निकाली और उसे देखा। ऐलिस ने पहले कभी ऐसा ख़रगोश नहीं देखा था, इसलिए वह उसके पीछे दौड़ी।",
};
const TRANSLATIONS = {
  en: "It had no pictures or conversations in it.",
  kn: "ಅದರಲ್ಲಿ ಚಿತ್ರಗಳಾಗಲಿ ಸಂಭಾಷಣೆಗಳಾಗಲಿ ಇರಲಿಲ್ಲ.",
  hi: "उसमें न चित्र थे, न बातचीत।",
};

export function answerFor(language, preset, status = "answered") {
  if (status === "declined_spoiler")
    return "That comes later in the book. I look only at the pages you have read.";
  if (status === "not_in_text") return "The pages you have read do not say this.";
  if (status === "from_memory") return "You wrote about this after an earlier chapter.";
  return (preset === "translate" ? TRANSLATIONS : ANSWERS)[language];
}

const WORDS = {
  en: {
    place: (book, chapter) => `You stopped in ${book}, in the chapter “${chapter}”.`,
    scene:
      "Alice has grown too tall for the hall, and she cries until there is a pool around her. Then the Rabbit comes back, drops his fan and gloves, and runs away.",
    line: "At your place, the book says this.",
    memory: "You noted: “I argue with myself like Alice does, most of all before a big meeting.”",
    question: "Alice asks who she is today. What would you answer for her?",
    plan: (minutes, chapter) =>
      `You have ${minutes} minutes today. That takes you further into “${chapter}”.`,
  },
  kn: {
    place: (book, chapter) => `ನೀವು ${book} ಪುಸ್ತಕದ “${chapter}” ಅಧ್ಯಾಯದಲ್ಲಿ ನಿಲ್ಲಿಸಿದ್ದೀರಿ.`,
    scene:
      "ಆಲಿಸ್ ತುಂಬಾ ಎತ್ತರವಾಗಿ ಬೆಳೆದು ಅಳುತ್ತಾಳೆ. ಆಗ ಮೊಲ ಹಿಂತಿರುಗಿ ಬಂದು ತನ್ನ ಬೀಸಣಿಗೆ ಮತ್ತು ಕೈಗವಸುಗಳನ್ನು ಬೀಳಿಸಿ ಓಡಿಹೋಗುತ್ತದೆ.",
    line: "ನೀವು ನಿಲ್ಲಿಸಿದ ಜಾಗದಲ್ಲಿ ಪುಸ್ತಕ ಹೀಗೆ ಹೇಳುತ್ತದೆ.",
    memory: "ನೀವು ಬರೆದಿದ್ದೀರಿ: “ದೊಡ್ಡ ಸಭೆಯ ಮೊದಲು ನಾನು ಆಲಿಸ್‌ನಂತೆ ನನ್ನೊಂದಿಗೇ ವಾದಿಸುತ್ತೇನೆ.”",
    question: "ತಾನು ಇಂದು ಯಾರು ಎಂದು ಆಲಿಸ್ ಕೇಳುತ್ತಾಳೆ. ಅವಳಿಗೆ ನೀವು ಏನು ಹೇಳುತ್ತೀರಿ?",
    plan: (minutes) => `ಇಂದು ನಿಮಗೆ ${minutes} ನಿಮಿಷ ಇದೆ. ಈ ಅಧ್ಯಾಯದಲ್ಲಿ ಇನ್ನಷ್ಟು ಮುಂದೆ ಹೋಗಬಹುದು.`,
  },
  hi: {
    place: (book, chapter) => `आप ${book} के अध्याय “${chapter}” में रुके थे।`,
    scene:
      "ऐलिस बहुत लंबी हो गई है और रोने लगती है। फिर ख़रगोश लौटता है, अपना पंखा और दस्ताने गिराकर भाग जाता है।",
    line: "जहाँ आप रुके थे, वहाँ किताब यह कहती है।",
    memory: "आपने लिखा था: “किसी बड़ी बैठक से पहले मैं ऐलिस की तरह ख़ुद से बहस करता हूँ।”",
    question: "ऐलिस पूछती है कि आज वह कौन है। आप उसे क्या जवाब देंगे?",
    plan: (minutes) => `आज आपके पास ${minutes} मिनट हैं। इतने में आप इस अध्याय में आगे बढ़ जाएँगे।`,
  },
};

export function briefingFor({ reader, book, place, plan, chapterAt }) {
  const say = WORDS[reader.language];
  const chapter = chapterAt(book, place.current_seq);
  const passage = chapter.passages.find((p) => p.seq === place.current_seq);
  const first = passage.content.split(/(?<=[.!?:;])\s/)[0];
  const memory = reader.memories.find(
    (m) => m.status === "active" && m.kind === "semantic" && m.book_id === book.id,
  );
  const corrected = memory?.evidence[0].type === "MEMORY_CORRECTED";
  const known = passage.content.startsWith("Alice took up the fan");
  const words_left = chapter.passages
    .filter((p) => p.seq > place.current_seq)
    .reduce((sum, p) => sum + p.content.split(" ").length, 0);
  const quotes = [{ seq: passage.seq, quote: first.slice(0, 150) }];
  const parts = [
    {
      kind: "place",
      text: say.place(book.title, chapter.title),
      evidence: { chapter_title: chapter.title, seq: place.current_seq },
    },
    known || reader.story
      ? { kind: "scene", text: say.scene, evidence: { quotes } }
      : { kind: "line", text: say.line, evidence: { quotes } },
  ];
  if (memory)
    parts.push({
      kind: "memory",
      text: corrected ? `You noted: “${memory.text}”` : say.memory,
      evidence: { memory_id: memory.id },
    });
  if (known) parts.push({ kind: "question", text: say.question, evidence: null });
  if (plan)
    parts.push({
      kind: "plan",
      text: say.plan(plan.minutes, chapter.title),
      evidence: { minutes: plan.minutes, words_left, asked: reader.plan !== null },
    });
  return {
    id: `${book.id}-${reader.language}`,
    book_id: book.id,
    book_title: book.title,
    language: reader.language,
    current_seq: place.current_seq,
    created_at: new Date().toISOString(),
    audio_seconds: null,
    parts,
    story: known || reader.story ? "ready" : "available",
  };
}

/** The first request writes only the newest chapter, so that the page shows how to get the rest. */
export function recapFor(reader, book, place) {
  const read = book.chapters.filter((c) => c.first_seq <= place.furthest_seq);
  const chapters = reader.told.has(book.id) ? read : read.slice(-1);
  reader.told.add(book.id);
  return {
    book_id: book.id,
    book_title: book.title,
    language: reader.language,
    chapters: chapters.map((chapter) => {
      const passage = chapter.passages.find((p) => p.kind !== "heading") ?? chapter.passages[0];
      return {
        chapter: chapter.ordinal,
        title: chapter.title,
        text: `This mocked text tells what happens in ${chapter.title}, up to your page.`,
        quotes: [{ seq: passage.seq, quote: passage.content.split(" ").slice(0, 12).join(" ") }],
      };
    }),
    more: chapters.length < read.length,
  };
}
