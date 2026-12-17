Next (in order of payoff):
1. Record with `sounddevice` (already installed, used for playback) instead of rec/SoX.
   The audio lands in Python as it comes in, which unlocks:
   - Stop recording automatically when you finish speaking.
   - Avoid pressing Enter each time.
   - Allow interruptions while it's speaking (get it to stop talking when i interrupt it).
   - Later: a wake word, such as "Hey Winston".
2. Skills:
   - Reminders are stored but never announced: speak due reminders at the right time.
   - to do list
   - shopping list
   - access google calendar
   - answer questions about weather
   - gas prices
   - find answers on the internet
3. Start automatically when the Mac boots, and run in the background.

Someday:
- external speaker/listener (by button), maybe raspberry pi. If so, Docker makes sense
  there (Linux can pass the sound card into a container), once step 1 has
  removed the last macOS-only part (rec/SoX).
- M5: same as the M1 move, then bump MODEL to something bigger.
