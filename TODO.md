- push to github
- move to the M1: clone, ./setup.sh, copy winston.db across (see README > INSTALLATION)
  - try gemma3:12b against qwen3:8b and keep whichever talks better

After the move to the M1 (in order of payoff):
1. Better voice: replace `say` with Kokoro TTS (or Piper, which is faster but sounds
   about as good as Daniel). Python then controls playback, which also makes
   interrupting easier.
2. Record with `sounddevice` instead of rec/SoX. The audio lands in Python as it comes in,
   which unlocks:
   - Stop recording automatically when you finish speaking.
   - Avoid pressing Enter each time.
   - Allow interruptions while it's speaking (get it to stop talking when i interrupt it).
   - Later: a wake word, such as "Hey Winston".
3. Skills:
   - Reminders are stored but never announced: speak due reminders at the right time.
   - to do list
   - shopping list
   - access google calendar
   - answer questions about weather
   - gas prices
   - find answers on the internet
4. Start automatically when the Mac boots, and run in the background.

Someday:
- external speaker/listener (by button), maybe raspberry pi. If so, Docker makes sense
  there (Linux can pass the sound card into a container), once steps 1 and 2 have
  removed the macOS-only parts.
- M5: same as the M1 move, then bump MODEL to something bigger.
