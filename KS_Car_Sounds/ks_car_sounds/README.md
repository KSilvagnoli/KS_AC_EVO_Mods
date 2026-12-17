# KS Car Sounds

Two sounds Assetto Corsa EVO leaves out: the turn signal lever springing back after a turn, and the parking brake going on and off. 47 cars have their own.

**Install:** close the game and run `Install.bat`. It opens the game's properties in Steam: paste the line it copied into Launch Options. The sounds then start and close with the game, and nothing runs when you are not playing. Other launchers work too, because the game sends itself through Steam.

**Without Launch Options:** start the game with `Play with sounds.bat`. If the game is already running, it adds the sounds to it.

**Remove:** run `Uninstall.bat` and clear the Launch Options before you delete this folder.

**Volume:** open the side menu in the game and click KS Car Sounds. You hear each volume as you set it. Switching the app off there mutes the sounds.

**Parking brake sounds** need KS Parking Brake (folder `ks_parking_brake` beside this one). It starts with the game too.

**Several sounds at once:** they mix through the sound engine that comes with Windows 10 and 11. If that can't start, `log.txt` says "simple sound" and they play one at a time.

**Listen:** open `Listen to the clicks.html` or `Listen to the handbrakes.html`. `Check sounds.bat` tests all files.

**Needs:** Python 3.10 or newer, and the ACE UI App Loader for the side menu page.

If you share this, keep `Sources.md` and `Handbrake sources.md` with it. They hold the credits.
