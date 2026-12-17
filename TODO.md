x add git
- push to github
x it needs a better voice (like british)
- in README.md add setup instructions (how i got it running on this computer) so i could repeat it on another computer if necessary
x it sorts conversations, it figures out if it should add to existing or start a new one
- get it to stop talking when i interrupt it
x Context survives while assistant.py is running. Add SQLite storage so your assistant can:
  x Remmeber its name (Winston)
  x Remember previous conversations.
  x Remember personal preferences (brevity, sarcasm)
  x Remember your home location.
  x Remember shopping lists and reminders.
  x Retain useful information after restarting your Mac.
- Reminders are stored but never announced: speak due reminders at the right time.
- Speed: each turn takes 10-30s because the model runs on CPU. Try qwen2.5:1.5b or a faster Mac.

What skills do i want it to?
- to do list
- reminders
- shopping list
- access google calendar
- answer questions about weather
- gas prices

Improve interaction:
- Stop recording automatically when you finish speaking.
- Avoid pressing Enter each time.
- Add a wake word, such as "Hey Winston".
- Allow interruptions while it's speaking.
- external speaker/listener (by button), maybe raspberry pi
- Start automatically when the Mac boots.
- Run in the background.
