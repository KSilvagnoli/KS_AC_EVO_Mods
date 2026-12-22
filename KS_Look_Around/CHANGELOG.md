# KS Look Around changelog

## 1.0.2, 2026-12-22
- Install.bat stops with a clear message, and changes nothing, when the folder isn't in `Saved Games\ACE` yet (for example run straight from the zip or from Downloads). Before, it copied a line for Steam that pointed at that old spot, and the game wouldn't start.
- Install.bat also stops when it runs with the Python from the Microsoft Store, which Steam can't always start, and says where to get Python instead.

## 1.0.1, 2026-12-20
- Fixed: Install.bat, and the line in Steam, crashed on Windows in German and other languages. It read the list of running programs in the wrong code page ("ausgeführt").
- The line copied for Steam keeps letters like ä, ö and ü in your user folder.
- Install.bat gives the other KS mods the newest copy of `with_game.py`, since the line in Steam may point at any of them.

## 1.0.0, 2026-12-17
- First version. Hold the right mouse button to look around, let go to keep the view, double-click to look ahead again.
- Settings in the side menu: which button, speed, smoothness, go back by itself, flip directions.
- Works next to OpenTrack.
