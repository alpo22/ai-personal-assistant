- move to the M1: clone, ./setup.sh, copy winston.db across (see README > INSTALLATION)

After the move to the M1 (in order of payoff):
1. Kokoro voice (voice.py) is written but untested: it can't run on the Intel Mac.
   On the M1, check it sounds right and how long it waits before speaking.
   Needs macOS 13+ and Python 3.10-3.14 there (setup.sh handles Python).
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
