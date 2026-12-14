# Reviewed look-alike character names

Some status-panel names differ only by uppercase `I` and lowercase `l`, which can
render identically. Repeating the OCR does not establish the intended spelling.
An operator can opt one database-managed streamer into a reviewed name group.
Other streamers retain their existing name matching and search behavior.

In the private admin dashboard, open **Streamers → Configure → Reviewed name
disambiguation**. Enter the exact canonical spellings and their first-job families,
one per line, for example:

```text
CharAl | Rogue
CharAI | Magician
```

Choose **Review streamer settings**, inspect the proposed settings, then **Confirm
settings**. Saving registers missing character records and their reviewed family;
existing IDs, jobs, selections and history are preserved. Automatic character
recognition must be enabled. Explicitly registered names can be recognized with
automatic discovery off. Clearing the list disables the exception; it does not
remove characters, merge history or undo a previous selection.

Each group must differ only in I/l spelling and have distinct families: Swordsman,
Magician, Archer or Rogue. Later jobs inherit their first-job family through the
existing job table. Names and family assignments must be manually verified first;
the pixels cannot verify the spelling. A saved conflicting job, invalidated name,
duplicate or differently cased saved label must be reviewed before enabling it.

For a listed group, capture reads the current job alongside the name each time.
Both reads must qualify at the existing 0.90 identity threshold. Switching still
requires two fresh, distinct full-frame observations within the normal confirmation
window. Unknown jobs, missing names, duplicate/stale frames and competing HUDs
cannot establish identity; ambiguous readings stay held. A level drop alone never
selects another character. The normal level/EXP checks still apply after selection.
An edited policy requires new confirmations; in-flight captures under the old
roster revision are drained without using the new rule.

Raw OCR spelling, scores and pixels remain unchanged. The serialized writer
recomputes the canonical identity from the current per-streamer settings and job
evidence, recording its decision and policy revision privately. Capture-supplied
resolution annotations are not trusted. Renamed/deleted or invalidated targets
are never recreated by the exception; update the reviewed configuration to match.

Both listed spellings become search aliases for each other in the Streamers and
Characters lists and the profile's character picker. Displayed names and character
URLs retain their canonical spelling and ID. These aliases do not apply globally
and stop being published when the rule is cleared or the character is invalidated.

This mechanism cannot distinguish two look-alike names in the same job family.
It also cannot prove that a streamer owns a character visible in a guest video.
Those cases still need manual review. Missing job text can hold tracking longer
than ordinary name matching; that is intentional for an opted-in collision.

Verified with synthetic switching/restart/invalid-evidence cases, public alias
publication and removal, the protected admin form, and three private native 1080p
frames through the real OCR pipeline. Deployment and production activation are
separate operator actions; no streamer is automatically opted in.
