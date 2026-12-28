# Manual tests with a real webcam

Do this with the finished `AirWhiteboard.exe`, best on a PC without Python. Tick what works and write down what doesn't.

PC: ______________  Date: ______________

## Start
- [ ] The start screen shows green ticks for settings, screen, OpenCV, MediaPipe, hand model and webcam
- [ ] The whiteboard opens maximised, and no black window appears
- [ ] The webcam picture is never visible

## Hand
- [ ] Moving the hand right moves the pointer right; the same for left, up and down
- [ ] The left hand alone does nothing
- [ ] The back of the right hand does nothing
- [ ] Without a hand, the panel says "Hand Not Detected"

## Drawing
- [ ] Joined fingers draw, and split fingers end the line
- [ ] Joining again starts a new line that is not connected to the old one
- [ ] Two minutes of normal writing: no line breaks by itself
- [ ] A hand that leaves the picture ends the line. Coming back with joined fingers draws nothing

## Colours
- [ ] Thumb = red, thumb + index = green, thumb + index + middle spread = yellow
- [ ] New lines have the new colour, and old lines keep theirs
- [ ] Changing the colour while drawing ends the line without a visible tail

## Eraser
- [ ] A still open palm shows a pale circle and deletes nothing
- [ ] A moving palm deletes every line it touches, always the whole line
- [ ] One undo brings back everything from one erasing movement

## Undo and Clear All
- [ ] A still fist undoes one step, however long it is held
- [ ] The first fist after erasing only puts the eraser away
- [ ] After an undo, the open palm brings up the eraser after about 1.3 seconds
- [ ] Both open palms for 0.7 seconds clear everything, and one undo brings it back
- [ ] Five minutes of normal use: nothing is cleared or undone by accident

## Window and webcam
- [ ] F11 (or Fn + F11) switches fullscreen, and Esc leaves it
- [ ] Making the window smaller keeps the shape of the drawing
- [ ] Switching to another program while drawing ends the line and turns the webcam light off
- [ ] Coming back starts the webcam again, and the drawing is still there
- [ ] The same with minimise and restore
- [ ] Started while another program uses the webcam: the whiteboard opens, says so, and recovers
- [ ] USB webcam only: unplug it and plug it in again. The program recovers

## Closing and privacy
- [ ] The webcam light goes off after closing
- [ ] After the next start, the canvas is empty
- [ ] A value changed in `settings.json` still works after a restart
- [ ] `%APPDATA%\AirWhiteboard` and `%LOCALAPPDATA%\AirWhiteboard` contain only the settings file and logs
