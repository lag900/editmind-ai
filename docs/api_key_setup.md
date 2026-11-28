# Free API keys for SoundX/MotionX scale sources

Keys are secrets: never paste them in chat. When you have one, tell
Instinct "save my Freesound key" (or Pixabay) and it will give you a
vault link — the key goes straight into the vault, local only, never
committed to git. EditMind reads keys from the vault at runtime.

## Freesound (SoundX scale source)
1. Create a free account at https://freesound.org/home/register/
2. Go to https://freesound.org/apiv2/apply/ and apply for an API key
   (description: "local video editing sound library").
3. Keys are usually issued immediately.
4. Licence reality: every sound is CC0, CC-BY-4.0, or CC-BY-NC-4.0.
   EditMind's adapter filters CC-BY-NC out of commercial profiles and
   stores attribution text per asset automatically.

## Pixabay (MotionX + more sounds)
1. Create a free account at https://pixabay.com/accounts/register/
2. Open https://pixabay.com/api/docs/ — your key is shown on that page
   once logged in.
3. Licence reality: Pixabay Content License, commercial OK, prohibited
   uses apply (trademarks, merchandise, sensitive use) — the adapter
   records the licence URL per asset.
