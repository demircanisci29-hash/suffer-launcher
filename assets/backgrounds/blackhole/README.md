# Black hole background

```
video/                 every supported video in this folder is played, in natural file-name order
    01-event-horizon.mp4
    02-accretion-tide.mp4
    03-photon-ring.mp4
still/blackhole.jpg    shown while the videos load, are switched off or cannot be played
```

## Your own videos
Put files into `video/` and press **Settings → Appearance → Playlist → Refresh**, or choose another folder under *Video folder*.

* Formats: `.mp4`, `.m4v`, `.mov`, `.webm`, `.mkv` (whatever Qt Multimedia can decode on the computer; H.264 in MP4 is the safest).
* Recommended: 1920 x 1080, 24-30 fps, 10 seconds or longer, without sound (sound is never played).
* The picture is cropped to the window, never stretched.
* Bright videos are fine: highlights are compressed automatically so that text stays readable.
* Hidden files, empty files and `*.part*` files are ignored. A file that cannot be played is skipped and named in the settings.
* No video at all is fine, too: the still image is shown, and without that a painted dark gradient.

## The built-in videos
Original footage, rendered for this project by `tools/make_blackhole_videos.py` (a ray tracer for a Schwarzschild black hole that
runs on the graphics card). No third-party material. Every clip is a seamless 12-second loop. To render them again or to change the
camera and the colours, edit `SCENES` in that file and run it; it needs an OpenGL 3.3 graphics card and `ffmpeg`.
