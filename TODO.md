- push to github
- get it to stop talking when i interrupt it
- Reminders are stored but never announced: speak due reminders at the right time.
- Each message takes 10-30s because the model runs on CPU. I could use the M1 for this:
  - it'd be 5-10x faster
  - i could use a bigger model

- can this be packaged up so its easier to share? docker?

What skills do i want it to?
- to do list
- reminders
- shopping list
- access google calendar
- answer questions about weather
- gas prices
- find answers on the internet

Improve interaction:
- Stop recording automatically when you finish speaking.
- Avoid pressing Enter each time.
- Add a wake word, such as "Hey Winston".
- Allow interruptions while it's speaking.
- external speaker/listener (by button), maybe raspberry pi
- Start automatically when the Mac boots.
- Run in the background.
- could get a better voice with `pip install piper-tts` or `Kokoro TTS`