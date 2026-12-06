# SvxLink patch tests

Build and test current upstream SvxLink with and without the updated
[PR #565](https://github.com/sm0svx/svxlink/pull/565) audio-priority feature.
The #619 voter fixes are already upstream; CI no longer builds the historical
`hobbyscoop` and `old` branches. Their reports below are retained for reference.

## Updated #565 patch

[patches/565-tx-audio-priority.patch](patches/565-tx-audio-priority.patch) applies to
upstream master, tested at `cba03b33a0b1e83c124da3ab30cff39c7d430ffa`.
It addresses the maintainer's inline reviews and general discussion:

* Generic integer priorities keep the logic core independent of EchoLink.
* Settings apply to audio sources, including all modules, not a named module.
* Priorities are local to `Logic::initialize`; no extra class member is needed.
* `Config::getValue` reads integers directly, rejects malformed/overflowing values,
  and preserves defaults when settings are absent. There is no string-to-bool parsing.
* Control blocks use braces; priorities are passed directly to the audio selector.
* The man page and example configuration document defaults and arbitration.

Set these in the relevant logic section (e.g. `[RepeaterLogic]`):

```ini
TX_AUDIO_PRIO_RX=20
TX_AUDIO_PRIO_LOGIC_CON=10
TX_AUDIO_PRIO_MODULE=0
```

These are the existing upstream defaults. Higher priority audio interrupts lower
priority audio. At equal priorities, the first active audio stream keeps the TX
until that stream ends, then the other active source can take over. Announcement
audio is mixed separately and is unaffected.

To replace `ECHOLINK_SAME_PRIORITY=1`, use:

```ini
TX_AUDIO_PRIO_RX=20
TX_AUDIO_PRIO_MODULE=20
```

This applies to all module audio, including EchoLink. The old EchoLink-specific
option is not included in the replacement patch. Settings take effect at startup.

To apply to another clean SvxLink checkout:

```bash
git apply --check /path/to/svxlink-testing/patches/565-tx-audio-priority.patch
git apply /path/to/svxlink-testing/patches/565-tx-audio-priority.patch
```

## Build and run

Requires Docker Engine with the Compose plugin and Python 3.11+. Run from this
repository's root, with permission to access Docker:

```bash
python3 -m venv venv
. venv/bin/activate
pip install -r requirements.txt
./scripts/build-images.sh priority
BRANCH=priority pytest --html=report-priority.html --self-contained-html
```

Use `master` instead of `priority` for the upstream control run. Builds always fetch
upstream master and create a clean temporary source snapshot. The `priority` variant
applies the tracked patch with a checked application before building; neither variant
includes the old #619 patches. The fetched commit is printed and recorded in an image
label. Run the GitHub Action named `Test` to build and test both variants.

The Compose project is isolated as `svxlink-testing`; containers do not expose host
ports. Capture files are cleared per test. Do not run these suites concurrently in
the same checkout because they share capture files and containers.

## Tests

[tests/test_audio_priority.py](tests/test_audio_priority.py) verifies transmitted
audio through the real logic core and `ModuleEchoLink`, using an offline peer on
127.0.0.2. The peer exchanges RTCP SDES and sends GSM-encoded 600 Hz RTP audio.
The module binds to 127.0.0.1 and its directory endpoint is also loopback, so no
EchoLink credentials, public directory, radio hardware or public traffic are needed.
RF is a 300 Hz simulated receiver; a linked logic core supplies a 900 Hz tone.
The detector checks fresh, sustained TX audio, rather than only internal state.

Coverage includes both arrival orders, defaults and explicit defaults, equal priority,
module precedence, RX priority changes, negative priorities, linked-logic precedence,
release/handover, and rejected non-integer/overflowing settings. Tests requiring new
settings are skipped for unpatched master; default arbitration is tested on both.
The original 12 voter/PTT/audio regression tests remain unchanged.

For an explicit negative control, run a patched-behavior test using the upstream
image. This must fail because upstream ignores `TX_AUDIO_PRIO_MODULE`:

```bash
BRANCH=priority SVXLINK_IMAGE=svxlink:master pytest \
  'tests/test_audio_priority.py::test_rf_echolink_priority[equal-priority-echolink]'
```

## Latest validation — 6 December 2026

Both build variants succeeded through `scripts/build-images.sh` using upstream
`cba03b33`. The patched image passed **43 tests**: 22 audio-arbitration scenarios,
9 invalid-value checks and the original 12 voter regressions.
[Patched report](report-priority.html).

Unpatched upstream passed **20 tests**, with **23 skipped** because they require
the new settings (custom-priority scenarios and invalid-value checks). The passing
checks include eight default audio-arbitration scenarios and all 12 voter regressions.
[Upstream control report](report-master.html).

The equal-priority, EchoLink-first negative control failed on unpatched upstream as
expected: fresh TX measurements were 300 Hz RF rather than 600 Hz EchoLink. This
confirms the new test detects the missing feature.

## Historical upstream review — 6 December 2026

The original voter [PR #186](https://github.com/sm0svx/svxlink/pull/186) was superseded
by [PR #193](https://github.com/sm0svx/svxlink/pull/193), merged in 2017.
[Commit `bd629e3c`](https://github.com/sm0svx/svxlink/commit/bd629e3c5829899c39c6540ff4914c35a72a64aa)
landed on 18 July 2023, fixing #618 and closing #619 with equivalent and additional
voter muting/state-reporting fixes. #565 remains unmerged; the replacement patch above
is maintained on the PR source branch, with integration tests in this repository.

Before the #565 port, the original 12-test suite produced:

| Version | Commit | Passed | Failed | Report |
|---------|--------|-------:|-------:|--------|
| upstream master | `cba03b33` | 12 | 0 | superseded by current master report |
| hobbyscoop (2023) | `fd1ca700` | 7 | 5 | [historical report](report-hobbyscoop.html) |
| old (2018 patches) | `c845fab8` | 10 | 2 | [historical report](report-old.html) |

The `old` failures concern muted-receiver state reporting. The `hobbyscoop` failures
are both re-enable tests, both muted-receiver state tests, and switching back to the
weaker receiver (also reproduced alone). The modern-branch disable tests actually
send `MUTE`; they do not cover the separate `DISABLE` command.

# Historical investigation (2023)
Patches loaded in hobbyscoop branch:
 * [update voter PTY on enable/disable of Rx](https://github.com/sm0svx/svxlink/commit/624f77f16c9ffa9069bbe0efd869a7dc6db2dab8)
 * [always send all fields to voter PTY](https://github.com/sm0svx/svxlink/commit/fd1ca7004e7b8824eaad2e079003227b0bb07e48)
 * [force close squelch on MUTE](https://github.com/sm0svx/svxlink/commit/2f8a0dbe2e92359eaa53feeb2f0fc855a988ad10)
 * branch SHA [fd1ca700](https://github.com/hobbyscoop/svxlink/commit/fd1ca7004e7b8824eaad2e079003227b0bb07e48)

## Summary
When comparing the 2018 patches against upstream master ([8493ff1](https://github.com/sm0svx/svxlink/commit/8493ff1c66236e1d058306a7105f7303e3285d90)),
the main difference is that with the 2018 patches the enabled state was responded to [in the voter](https://github.com/hsmade/svxlink/blob/master/src/svxlink/trx/Voter.cpp#L809) 
which [is not the case anymore in upstream](https://github.com/sm0svx/svxlink/blob/8493ff1c66236e1d058306a7105f7303e3285d90/src/svxlink/trx/Voter.cpp#L818).
Instead, in upstream the DISABLE command (which uses `MUTE_ALL`), stops the siglev and squelch updates from coming into the voter at all,
and the MUTE command (which uses `MUTE_CONTENT`) lets them through. 
Due to this, MUTE fails to make an active receiver inactive. It will stay selected, without any audio.

A receiver is disabled on MUTE as per [this code](https://github.com/sm0svx/svxlink/blob/master/src/svxlink/trx/Voter.cpp#L1392C5-L1392C17).
And then during selection of a new bestrx, it's disabled state is [taken into account](https://github.com/sm0svx/svxlink/blob/master/src/svxlink/trx/Voter.cpp#L751).
When issuing DISABLE on a remote, the 'deselection' is triggered by [setting the squelch state](https://github.com/sm0svx/svxlink/blob/master/src/svxlink/trx/NetRx.cpp#L256-L262)
and then [this code](https://github.com/sm0svx/svxlink/blob/master/src/svxlink/trx/Voter.cpp#L829) starts a vote.

To make sure an active receiver is 'deselected' when MUTE is issued, we can add `sql_is_open = false;` before [the break](https://github.com/sm0svx/svxlink/blob/8493ff1c66236e1d058306a7105f7303e3285d90/src/svxlink/trx/NetRx.cpp#L253).
This triggers the voter to call `findBestRx`, similarly to how this happens for DISABLE.
This however overrides the squelch state of the muted receiver, which introduces another problem:
if the now inactive receiver is enabled again, and the actual squelch on the receiver is still open, 
it is not selected by the voter, as the voter still thinks the squelch is closed after overriding it.

# The tests
The code for the tests can be found in [tests/test_original.py](tests/test_original.py).

## Running tests using MUTE command to silence remote
This is close to the 2018 patches, as it invokes `MUTE_CONTENT` (see [here]([here](https://github.com/hsmade/svxlink/blame/master/src/svxlink/trx/Voter.cpp#L192)).
However, the decisions made when a remote is muted, are different then in the 2018 patches.
The results are for the `hobbyscoop` branch.

### test_reselect_open_disable_enable
Test description: the voter should reselect if an open remote is enabled after disable
This works correctly with the 2018 patches.

Test sequence:
* open squelch for remote1
* mute remote1
* expect TX to be off
* enable remote1
* expect TX to be on and remote1 to be active

This fails in the last step. This happens because the squelch state is overwritten by NetRx.cpp function `NetRx::setMuteState`
when the receiver is muted. This is needed to deselect the receiver when it happens to be active, so a re-election is done
for the best RX.

### test_reselect_open_disable_enable_interrupt
Test description: the voter should reselect a receiver that is disabled and then enabled, if another receiver was selected during disable
This works correctly with the 2018 patches.

Test sequence:
* open squelch for remote1 and remote2
* expect TX to be on and remote1 to be selected (has higher siglev)
* mute remote1
* expect remote2 to be selected
* enable remote1
* expect remote1 to be re-selected because of higher siglev

This fails in the last step. This happens because the squelch state is overwritten by NetRx.cpp function `NetRx::setMuteState`
when the receiver is muted. This is needed to deselect the receiver when it happens to be active, so a re-election is done
for the best RX.
