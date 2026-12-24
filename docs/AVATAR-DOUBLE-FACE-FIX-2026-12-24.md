# Avatar double-face fix — Dec 24, 2026

Founder laptop test + screenshots (`image_0_2_u9qi.jpg`, `12799_1_uba2.jpg`):
overlay eyes still visible on Enforcer, cheesy, double face not fixed.

## Root cause
#143 removed pupil dots, #145 kept always-visible black brow bars
(`bg-black/45`, 12% wide) + dark blink lids (`bg-black/55`) in
`FaceOverlay` (AvatarMouth.js, main 43fa0d7 blob 7165cd6). On desktop
(md:h-56) drawn bars/lids over the portrait's real brows/eyes read as a
second face.

## Fix
`FaceOverlay` draws NO eyes, brows, or lids at any size. Portrait's real
face only. Movement preserved: avatar-alive portrait sway, MouthOverlay
speech motion, head-cue transform; expression exposed as data attributes.
Voices untouched (Teacher unchanged, Enforcer distinct). Paper only.

## Tests
`avatarEyesFixDec24.test.js` 3/3 pass.

## Honest gap
No drawn blink anymore — blink is data-only; visible motion is sway +
mouth. Device verdict owed after merge/deploy (founder tap).
Rollback: revert merge commit.
