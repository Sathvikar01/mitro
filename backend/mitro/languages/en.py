"""English: every fixed sentence of the app."""

TEXT = {
    # ai/answers.py
    "spoiler": "That part is ahead of where you are, so I will not tell you. Read on to find out.",
    "nothing_read": "You have not read any text of this book yet. Read a little, then ask me again.",
    # ai/validation.py
    "not_in_text": "The pages you have read do not say this.",
    "nothing_kept": "I have nothing about this from your earlier reading.",
    "from_memory": "This is what I kept from your earlier reading.",
    # memory/when.py: the question names a time that can be many days
    "which_day": "Which day do you mean? Write for example “yesterday”, “last Sunday” or “12 March”.",
    # ai/prompts.py: the model sees these as examples
    "narrator": "the narrator",
    "brief_example": (
        "Mira climbs to the lamp room and finds that the lamp has gone out. A lantern stands by the gate, and nobody is near it.",
        "Who left the lantern at the gate?",
    ),
    "recap_example": "Mira climbs to the lamp room and finds that the lamp has gone out. She carries oil up the stairs and lights the lamp again.",
    # companion/assembly.py
    "place": "You stopped in {title}, in the chapter {chapter}.",
    "short_place": "You stopped in {title}.",
    "back": "Welcome back to {title}. Your place is kept, in the chapter {chapter}.",
    "line": "At your place, the book says: “{quote}”",
    "chapter": "This is chapter {chapter} of {chapters}.",
    "percent": " You have read about {percent} percent of the book.",
    "time": {
        "finish": "In about {k} minutes you can finish this chapter.",
        "more": "In about {k} minutes you can finish this chapter and start the next one.",
        "book": "In about {k} minutes you can finish the book.",
        "next": "With {m} minutes, you can start the next chapter.",
        "part": "This chapter has about {k} minutes left. With {m} minutes, you can read {share} of it.",
    },
    "share": (
        "more than half",
        "about half",
        "about a third",
        "about a quarter",
        "a part",
    ),
    # companion/messages.py
    "button.open": "Continue reading",
    "button.start": "Start reading",
    "button.story": "Story so far",
    "button.page": "Open that page",
    "button.pause": "Pause for a week",
    "away": "It has been {days} days since your last reading. {place}",
    "last": "This is my last message until you read again. Your place is kept.",
    "week": "You read on {days} of the last 7 days.",
    "streak": "Your {days}-day streak ends at midnight. A few minutes of reading today keeps it.",
    "minutes": " That is about {minutes} minutes in all.",
    "marked": "The last line that you marked, in {title}: {quote}",
    "almost": "You are about {minutes} minutes from the end of {chapter}, in {title}.",
    "almost_all": "You are about {minutes} minutes from the end of {title}. This is the last chapter.",
    "then": "{weeks} weeks ago you marked this in {title}:\n{quote}",
    "note": "Your note: {note}",
    "finished": "You finished {title}. If you want to keep a last thought about it, write it or say it here.",
    "next.open": "{title} is still open, at your place.",
    "next.new": "{title} is in your library. You have not started it.",
    # companion/pause.py and companion/plan.py
    "quiet": (
        "No more messages today. The next one can come tomorrow.",
        "No messages for {days} days. Send /resume if you want them again before that.",
    ),
    "plan": (
        "{m} minutes is a good amount. Read about {w} words, up to the end of a chapter.",
        "{m} minutes is a good amount. Read about {w} words. Your stop is marked in the book.",
    ),
    # companion/recap.py
    "recap.title": "The story so far in {title}",
    "recap.more": "Some chapters are not written yet. Send /recap again in a minute.",
    "recap.by_ai": "Written by AI. It can be wrong.",
    # companion/replies.py
    "noted": "I kept your words with this book. You can delete them on the History page.",
    "paused": "The messages are off. Your briefing is still in the app when you want it.",
    "resumed": "The messages are on again. You get one a day at most.",
    "no_chat": "No Telegram chat is connected. You can connect one in Settings.",
    "command.recap": "The story so far, up to your page",
    "command.books": "Choose the book for this chat",
    "command.pause": "No messages for a week, or /pause 3 for three days",
    "command.resume": "Start the messages again",
    "command.help": "What you can write here",
    "command.stop": "End the messages",
    "help": "Ask about your book, by typing or by voice. Say “I have ten minutes” for a plan. Any other words are kept as your thought about the book.",
    # companion/telegram.py
    "chat.linked": "This chat is linked to Mitro. You get one briefing a day. Send /stop to end.",
    "chat.no_book": "Open a book in the app first. Then I can help you here.",
    "chat.books": "The books that you started. This chat is about the one with the ✓.",
    "chat.chosen": "This chat is now about {title}. Send /books to change it.",
    "chat.ask": "Connect this chat to the Mitro account {account}? What you write here is then saved in that account. Send /yes only if it is your account.",
    # memory/own_words.py
    "own.asked": "You asked: “{words}”",
    "own.noted": "You noted: “{words}”",
    "own.marked": "You marked: “{words}”",
}
