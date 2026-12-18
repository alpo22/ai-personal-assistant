Next (in order of payoff):
1. Tune listening on the M1 (microphone.py): end-of-speech delay.
   Later: a wake word, such as "Hey Winston", and interrupting by voice (needs
   headphones, or macOS echo cancellation: a bigger rewrite of the audio code).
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
  there (Linux can pass the sound card into a container). The macOS-only
  part left is the `say` fallback voice, used on Intel only.
- M5: same as the M1 move, then bump MODEL to something bigger.
