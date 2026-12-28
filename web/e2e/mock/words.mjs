// The words that a model would write. They are fixed, so that every picture is the same.
const ANSWERS = {
  en: "The Rabbit took a watch out of its waistcoat-pocket and looked at it. Alice had never seen a rabbit with a pocket, or with a watch, so she jumped up and ran after it.",
  kn: "ಮೊಲ ತನ್ನ ಸೊಂಟದ ಜೇಬಿನಿಂದ ಒಂದು ಗಡಿಯಾರವನ್ನು ತೆಗೆಯಿತು. ಆ ಗಡಿಯಾರವನ್ನು ನೋಡಿ ಆಲಿಸ್ ಆಶ್ಚರ್ಯಚಕಿತಳಾದಳು.",
  hi: "ख़रगोश ने अपनी जेब से एक घड़ी निकाली और उसे देखा। ऐलिस ने पहले कभी ऐसा ख़रगोश नहीं देखा था, इसलिए वह उसके पीछे दौड़ी।",
  te: "కుందేలు తన జేబులో నుండి ఒక గడియారం తీసి చూసింది. ఆలిస్ అలాంటి కుందేలును ఎప్పుడూ చూడలేదు, కాబట్టి ఆమె దాని వెనుక పరుగెత్తింది.",
  ta: "முயல் தன் சட்டைப் பையிலிருந்து ஒரு கடிகாரத்தை எடுத்துப் பார்த்தது. ஆலிஸ் அப்படிப்பட்ட முயலை இதற்கு முன் பார்த்ததில்லை, அதனால் அதன் பின்னால் ஓடினாள்.",
  ml: "മുയൽ തന്റെ കീശയിൽ നിന്ന് ഒരു വാച്ച് എടുത്ത് നോക്കി. ആലീസ് അങ്ങനെയൊരു മുയലിനെ മുമ്പ് കണ്ടിട്ടില്ലായിരുന്നു, അതിനാൽ അവൾ അതിന്റെ പിന്നാലെ ഓടി.",
  mr: "सशाने आपल्या खिशातून एक घड्याळ काढले आणि पाहिले. ॲलिसने असा ससा आधी कधीच पाहिला नव्हता, म्हणून ती त्याच्या मागे धावली.",
  bn: "খরগোশটি তার পকেট থেকে একটি ঘড়ি বের করে দেখল। অ্যালিস আগে কখনও এমন খরগোশ দেখেনি, তাই সে তার পিছনে দৌড়াল।",
  gu: "સસલાએ પોતાના ખિસ્સામાંથી એક ઘડિયાળ કાઢીને જોઈ. એલિસે આવું સસલું પહેલાં ક્યારેય જોયું નહોતું, તેથી તે તેની પાછળ દોડી.",
  pa: "ਖ਼ਰਗੋਸ਼ ਨੇ ਆਪਣੀ ਜੇਬ ਵਿੱਚੋਂ ਇੱਕ ਘੜੀ ਕੱਢ ਕੇ ਦੇਖੀ। ਐਲਿਸ ਨੇ ਪਹਿਲਾਂ ਕਦੇ ਅਜਿਹਾ ਖ਼ਰਗੋਸ਼ ਨਹੀਂ ਦੇਖਿਆ ਸੀ, ਇਸ ਲਈ ਉਹ ਉਸ ਦੇ ਪਿੱਛੇ ਦੌੜੀ।",
  or: "ଠେକୁଆଟି ନିଜ ପକେଟରୁ ଗୋଟିଏ ଘଣ୍ଟା ବାହାର କରି ଦେଖିଲା। ଆଲିସ୍ ଏପରି ଠେକୁଆ ପୂର୍ବରୁ କେବେ ଦେଖି ନଥିଲା, ତେଣୁ ସେ ତା ପଛରେ ଦୌଡ଼ିଲା।",
};
const TRANSLATIONS = {
  en: "It had no pictures or conversations in it.",
  kn: "ಅದರಲ್ಲಿ ಚಿತ್ರಗಳಾಗಲಿ ಸಂಭಾಷಣೆಗಳಾಗಲಿ ಇರಲಿಲ್ಲ.",
  hi: "उसमें न चित्र थे, न बातचीत।",
  te: "అందులో బొమ్మలు గానీ సంభాషణలు గానీ లేవు.",
  ta: "அதில் படங்களோ உரையாடல்களோ இல்லை.",
  ml: "അതിൽ ചിത്രങ്ങളോ സംഭാഷണങ്ങളോ ഉണ്ടായിരുന്നില്ല.",
  mr: "त्यात चित्रे नव्हती आणि संवादही नव्हते.",
  bn: "তাতে ছবিও ছিল না, কথোপকথনও ছিল না।",
  gu: "તેમાં ચિત્રો નહોતાં અને વાતચીત પણ નહોતી.",
  pa: "ਉਸ ਵਿੱਚ ਨਾ ਤਸਵੀਰਾਂ ਸਨ, ਨਾ ਗੱਲਬਾਤ।",
  or: "ସେଥିରେ ଚିତ୍ର ନଥିଲା କି କଥାବାର୍ତ୍ତା ନଥିଲା।",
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
    noted: "ನೀವು ಬರೆದ ಮಾತು",
    memory: "ನೀವು ಬರೆದಿದ್ದೀರಿ: “ದೊಡ್ಡ ಸಭೆಯ ಮೊದಲು ನಾನು ಆಲಿಸ್‌ನಂತೆ ನನ್ನೊಂದಿಗೇ ವಾದಿಸುತ್ತೇನೆ.”",
    question: "ತಾನು ಇಂದು ಯಾರು ಎಂದು ಆಲಿಸ್ ಕೇಳುತ್ತಾಳೆ. ಅವಳಿಗೆ ನೀವು ಏನು ಹೇಳುತ್ತೀರಿ?",
    plan: (minutes) => `ಇಂದು ನಿಮಗೆ ${minutes} ನಿಮಿಷ ಇದೆ. ಈ ಅಧ್ಯಾಯದಲ್ಲಿ ಇನ್ನಷ್ಟು ಮುಂದೆ ಹೋಗಬಹುದು.`,
  },
  hi: {
    place: (book, chapter) => `आप ${book} के अध्याय “${chapter}” में रुके थे।`,
    scene:
      "ऐलिस बहुत लंबी हो गई है और रोने लगती है। फिर ख़रगोश लौटता है, अपना पंखा और दस्ताने गिराकर भाग जाता है।",
    line: "जहाँ आप रुके थे, वहाँ किताब यह कहती है।",
    noted: "आपने लिखा था",
    memory: "आपने लिखा था: “किसी बड़ी बैठक से पहले मैं ऐलिस की तरह ख़ुद से बहस करता हूँ।”",
    question: "ऐलिस पूछती है कि आज वह कौन है। आप उसे क्या जवाब देंगे?",
    plan: (minutes) => `आज आपके पास ${minutes} मिनट हैं। इतने में आप इस अध्याय में आगे बढ़ जाएँगे।`,
  },
  te: {
    place: (book, chapter) => `మీరు ${book} పుస్తకంలో “${chapter}” అధ్యాయంలో ఆగారు.`,
    scene:
      "ఆలిస్ చాలా పొడవుగా పెరిగి ఏడుస్తుంది. అప్పుడు కుందేలు తిరిగి వచ్చి, తన విసనకర్రను, చేతి తొడుగులను పడేసి పారిపోతుంది.",
    line: "మీరు ఆగిన చోట పుస్తకం ఇలా చెబుతుంది.",
    memory: "మీరు రాసిన మాట: “పెద్ద సమావేశానికి ముందు నేను ఆలిస్‌లాగా నాతో నేనే వాదించుకుంటాను.”",
    question: "ఈ రోజు తాను ఎవరని ఆలిస్ అడుగుతుంది. మీరు ఆమెకు ఏమి చెబుతారు?",
    plan: (minutes) => `ఈ రోజు మీకు ${minutes} నిమిషాలు ఉన్నాయి. ఈ అధ్యాయంలో ఇంకా ముందుకు వెళ్ళవచ్చు.`,
  },
  ta: {
    place: (book, chapter) => `நீங்கள் ${book} புத்தகத்தின் “${chapter}” அத்தியாயத்தில் நிறுத்தினீர்கள்.`,
    scene:
      "ஆலிஸ் மிகவும் உயரமாக வளர்ந்து அழுகிறாள். பிறகு முயல் திரும்பி வந்து, தன் விசிறியையும் கையுறைகளையும் கீழே போட்டுவிட்டு ஓடிவிடுகிறது.",
    line: "நீங்கள் நிறுத்திய இடத்தில் புத்தகம் இப்படிச் சொல்கிறது.",
    memory: "நீங்கள் எழுதியது: “பெரிய கூட்டத்திற்கு முன்பு நான் ஆலிஸைப் போல என்னுடனேயே வாதிடுகிறேன்.”",
    question: "இன்று தான் யார் என்று ஆலிஸ் கேட்கிறாள். நீங்கள் அவளுக்கு என்ன பதில் சொல்வீர்கள்?",
    plan: (minutes) => `இன்று உங்களுக்கு ${minutes} நிமிடங்கள் உள்ளன. இந்த அத்தியாயத்தில் இன்னும் முன்னேறலாம்.`,
  },
  ml: {
    place: (book, chapter) => `നിങ്ങൾ ${book} എന്ന പുസ്തകത്തിലെ “${chapter}” എന്ന അധ്യായത്തിൽ നിർത്തി.`,
    scene:
      "ആലീസ് വളരെ ഉയരത്തിൽ വളർന്ന് കരയുന്നു. പിന്നെ മുയൽ തിരിച്ചുവന്ന്, തന്റെ വിശറിയും കൈയുറകളും താഴെയിട്ട് ഓടിപ്പോകുന്നു.",
    line: "നിങ്ങൾ നിർത്തിയ സ്ഥലത്ത് പുസ്തകം ഇങ്ങനെ പറയുന്നു.",
    memory: "നിങ്ങൾ എഴുതിയത്: “വലിയ യോഗത്തിന് മുമ്പ് ഞാൻ ആലീസിനെപ്പോലെ എന്നോടുതന്നെ തർക്കിക്കുന്നു.”",
    question: "ഇന്ന് താൻ ആരാണെന്ന് ആലീസ് ചോദിക്കുന്നു. നിങ്ങൾ അവളോട് എന്ത് പറയും?",
    plan: (minutes) => `ഇന്ന് നിങ്ങൾക്ക് ${minutes} മിനിറ്റ് ഉണ്ട്. ഈ അധ്യായത്തിൽ ഇനിയും മുന്നോട്ട് പോകാം.`,
  },
};

export function briefingFor({ reader, book, place, plan, chapterAt }) {
  const say = WORDS[reader.language] ?? WORDS.en; // The pictures need no more languages.
  const chapter = chapterAt(book, place.current_seq);
  const passage = chapter.passages.find((p) => p.seq === place.current_seq);
  const first = passage.content.split(/(?<=[.!?:;])\s/)[0];
  const memory = reader.memories.find(
    (m) => m.status === "active" && m.kind === "semantic" && m.book_id === book.id,
  );
  const [proof] = memory?.evidence ?? [];
  const seeded = proof?.words.startsWith("I argue with myself"); // This one has a translation.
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
      text: seeded ? say.memory : `${say.noted ?? "You noted"}: “${proof.words}”`,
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

// What a model would write for each chapter, up to the place where the sample reader stopped.
const RECAPS = {
  "Down the Rabbit-Hole":
    "Alice follows a White Rabbit with a watch down a deep hole and lands in a hall of locked doors. A golden key opens the smallest one, onto a garden she is too big to reach. She drinks from a bottle and shrinks, but the key is still up on the glass table. Then she finds a small cake and eats it.",
  "The Pool of Tears":
    "Alice grows more than nine feet tall. She can only look at the garden with one eye, and she cries until there is a pool around her. The Rabbit comes back, takes fright, and drops his gloves and fan. Alice picks them up and asks herself whether she is still the same girl.",
  "Chapter One":
    "Bimala remembers her mother, whose dark face had a beauty of its own. As a child she was angry that she looked like her. She is married into a Rajah’s house, to a man who is not the prince she had imagined, and she thinks about how devotion can be beautiful in itself.",
  "The Oil Seller":
    "Every evening an oil seller lights one lamp more than he has sold, and tells nobody why. On the seventh evening a child counts the lamps and asks for the one left over. He gives it to her with a saucer, which she must bring back in the morning.",
  "The Steps":
    "The child takes the lamp to the river steps and leaves it beside a loose stone that her father had complained about. People see the stone and step round it. In the morning the saucer comes back with two ripe guavas on it.",
};

/** The first request writes only the newest chapter, so that the page shows how to get the rest. */
export function recapFor(reader, book, place) {
  const read = book.chapters.filter((c) => c.first_seq <= place.furthest_seq);
  const chapters = reader.told.has(book.id) ? read : read.slice(-1);
  reader.told.add(book.id);
  return {
    book_id: book.id,
    book_title: book.title,
    language: "en", // The recaps exist only in English.
    chapters: chapters.map((chapter) => {
      const passage = chapter.passages.find((p) => p.kind !== "heading") ?? chapter.passages[0];
      return {
        chapter: chapter.ordinal,
        title: chapter.title,
        text:
          RECAPS[chapter.title] ?? `You are reading ${chapter.title}. There is no sample recap.`,
        quotes: [{ seq: passage.seq, quote: passage.content.split(" ").slice(0, 12).join(" ") }],
      };
    }),
    more: chapters.length < read.length,
  };
}
