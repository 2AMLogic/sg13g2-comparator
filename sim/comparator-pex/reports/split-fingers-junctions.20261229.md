# Finger count against junction size in the device-only slowdown (issue #686) -- DIAGNOSTIC

Not compliance evidence and not a statistic: deterministic transients, no Monte Carlo, no seeds, no sigma. No layout, sizing or spec change; DR-0002 is unchanged. No routing RC is in any new netlist.

Data: `split-fingers-junctions.20261229.json`. Raw envelopes: `reports/20261229-issue686-split.md`.

## Findings

**Read every number here as a comparison between simulations.** The pinned PSP model states a valid width of 0.15 to 10 um. These schematic cards are wider: `XMT` 40 um, `XMSW` 40 um, `XM1` 12 um, `XM2` 12 um. Restoring one compares in-range drawn fingers with an extrapolation of the model (four times its maximum width for `MT`). The deltas below are not an established physical timing penalty for splitting a valid device.

1. **Fingers account for the simulated slowdown; junction size does not.** On `td_a` over 45 corners, splitting into fingers costs +0.390 to +1.546 ns with schematic junctions. Changing to drawn junctions costs -0.017 to -0.006 ns at 24 fingers, so it is a slight speed-up.
2. **One transistor carries almost all of it.** At the slowest corner, restoring `MT` (the tail current source) alone recovers 1.463 ns of 1.502 ns in simulation. The next largest group is `M1_M2` at 0.136 ns.
3. **The likely mechanism in simulation is tail current.** With the testbench's 10 um mirror reference, eight 5 um cards pass 44.19 uA where one 40 um card passes 137.15 uA (VDS 0.2 V). Splitting the reference into 5 um cards takes device-only `td_a` from 2.319 to 1.635 ns, still above 1.5 ns.
4. **The all-shared diffusion scenario gains little.** With every end strip shared, `td_a` at that corner improves by 0.051 ns. Single groups move it in both directions, so this is not the largest gain over subsets of groups, which was not determined.

What follows for a later change (not decided here): look at `MT` and its mirror reference before diffusion, and first re-establish the schematic reference with cards inside the model's width range. The existing schematic timing results use the out-of-range cards, which are also not what is drawn.

## Netlists and scaling rule

| Leg | Fingers | Junctions |
|---|---|---|
| `schematic` (existing) | 24 cards | model defaults |
| `fingers64_schjunc` (new) | 64 drawn cards | schematic totals |
| `fingers24_drawnjunc` (new) | 24 schematic cards | drawn totals |
| `devonly` (existing) | 64 drawn cards | drawn |

Junctions are totalled per transistor and net. Schematic totals are the model defaults, on each of drain and source: area `W * 0.34 um`, perimeter `2 * (W + 0.34 um)`. For 64 fingers, every drawn `AS/AD` (and `PS/PD`) on a transistor's net is multiplied by schematic total / drawn total. For 24 fingers, the card carries the drawn totals of its drain and source nets. "Fingers" here means the per-card width as well as the count: the model sees 64 narrower devices. Generator: `make_split.py` (`--check`).

## Nominal reproduction

The device-only nominal point (tt, 27 C, 1.20 V) was re-run on batch before any new leg. All measurements are identical to `reports/devonly-nominal-sim.20261011.json`.

## 45-corner summary (ns)

| Leg | `td_a` (50 mV) min / median / max | `td_b` (1 mV) min / median / max | `td_c` (0.1 mV) min / median / max | `td_a` > 1.5 ns | `td_c` > 2.0 ns |
|---|---|---|---|---|---|
| `schematic` | 0.596 / 0.715 / 0.850 | 0.812 / 0.967 / 1.277 | 0.910 / 1.109 / 1.662 | 0/45 | 0/45 |
| `fingers64_schjunc` | 1.010 / 1.560 / 2.363 | 1.390 / 2.073 / 3.101 | 1.589 / 2.293 / 3.766 | 25/45 | 31/45 |
| `fingers24_drawnjunc` | 0.589 / 0.703 / 0.834 | 0.795 / 0.945 / 1.252 | 0.890 / 1.082 / 1.624 | 0/45 | 0/45 |
| `devonly` | 0.999 / 1.536 / 2.319 | 1.366 / 2.020 / 3.036 | 1.558 / 2.232 / 3.677 | 24/45 | 30/45 |
| `full_pex` | 1.338 / 2.040 / 2.994 | 1.820 / 2.709 / 3.896 | no value | 43/45 | no value |

## Separated effects, 45 corners (ns, paired per corner)

| Change | `td_a` min / median / max | `td_b` min / median / max | `td_c` min / median / max |
|---|---|---|---|
| fingers, schematic junctions | +0.390 / +0.845 / +1.546 | +0.520 / +1.089 / +1.963 | +0.587 / +1.192 / +2.104 |
| fingers, drawn junctions | +0.385 / +0.832 / +1.519 | +0.511 / +1.063 / +1.909 | +0.575 / +1.163 / +2.053 |
| junctions, 24 fingers | -0.017 / -0.012 / -0.006 | -0.029 / -0.021 / -0.015 | -0.038 / -0.026 / -0.019 |
| junctions, 64 fingers | -0.044 / -0.024 / -0.011 | -0.083 / -0.046 / -0.024 | -0.092 / -0.055 / -0.031 |
| both together | +0.379 / +0.821 / +1.502 | +0.496 / +1.044 / +1.880 | +0.556 / +1.136 / +2.016 |

## Ranking by restoring one matched pair at a time

Slowest corner by device-only `td_a`: `ss/novdd/-40C/params:vdd_val=1.32` (2.319 ns). `td_b` and `td_c` peak at `ss/novdd/-40C/params:vdd_val=1.08`, shown in the second table.

A gain is the ns removed from the device-only delay. "Both" replaces the pair's drawn cards with its schematic cards. "Fingers" replaces them with 24-finger cards that keep drawn junction totals. "Junctions" keeps the drawn fingers with schematic junction totals. `MT` and `MSW` have no partner and are restored singly. Single-group effects need not add up: compare their sum with the `all` row.

### `ss/novdd/-40C/params:vdd_val=1.32`: device-only `td_a` 2.319, `td_b` 2.950, `td_c` 3.173 ns

| Rank | Group | `td_a` both | `td_a` fingers | `td_a` junctions | `td_b` both | `td_c` both |
|---|---|---|---|---|---|---|
| 1 | `MT` | +1.463 | +1.462 | +0.007 | +1.830 | +1.903 |
| 2 | `M1_M2` | +0.136 | +0.154 | -0.019 | +0.134 | +0.114 |
| 3 | `M3_M4` | +0.026 | +0.019 | +0.008 | +0.039 | +0.054 |
| 4 | `MIAP_MIBP` | +0.003 | +0.000 | +0.003 | +0.002 | +0.002 |
| 5 | `MIAN_MIBN` | +0.002 | +0.000 | +0.002 | +0.001 | +0.001 |
| 6 | `MNAP2_MNBP2` | +0.001 | +0.000 | +0.001 | +0.001 | +0.001 |
| 7 | `MNAP1_MNBP1` | -0.001 | +0.000 | -0.001 | -0.000 | -0.001 |
| 8 | `MNAN1_MNBN1` | -0.001 | +0.000 | -0.001 | -0.001 | -0.001 |
| 9 | `MNAN2_MNBN2` | -0.001 | +0.000 | -0.001 | -0.001 | -0.001 |
| 10 | `M5_M6` | -0.008 | -0.001 | -0.007 | -0.005 | +0.002 |
| 11 | `M9_M10` | -0.010 | -0.000 | -0.009 | -0.014 | -0.015 |
| 12 | `M7_M8` | -0.015 | -0.001 | -0.014 | -0.025 | -0.029 |
| 13 | `MSW` | -0.029 | -0.016 | -0.013 | -0.032 | -0.033 |
| | sum of single groups | +1.567 | +1.617 | -0.044 | +1.929 | +1.998 |
| | `all` at once | +1.502 | +1.519 | -0.044 | +1.880 | +1.963 |

### `ss/novdd/-40C/params:vdd_val=1.08`: device-only `td_a` 2.119, `td_b` 3.036, `td_c` 3.677 ns

| Rank | Group | `td_a` both | `td_a` fingers | `td_a` junctions | `td_b` both | `td_c` both |
|---|---|---|---|---|---|---|
| 1 | `MT` | +1.267 | +1.267 | +0.009 | +1.642 | +1.779 |
| 2 | `M1_M2` | +0.126 | +0.146 | -0.021 | +0.088 | +0.064 |
| 3 | `M3_M4` | +0.030 | +0.022 | +0.008 | +0.099 | +0.180 |
| 4 | `MIAP_MIBP` | +0.003 | +0.000 | +0.003 | +0.002 | +0.001 |
| 5 | `MIAN_MIBN` | +0.002 | +0.000 | +0.002 | +0.001 | +0.000 |
| 6 | `MNAP2_MNBP2` | +0.002 | +0.000 | +0.002 | +0.002 | +0.002 |
| 7 | `MNAP1_MNBP1` | -0.001 | +0.000 | -0.001 | -0.001 | -0.001 |
| 8 | `MNAN1_MNBN1` | -0.001 | +0.000 | -0.001 | -0.001 | -0.001 |
| 9 | `MNAN2_MNBN2` | -0.001 | +0.000 | -0.001 | -0.001 | -0.001 |
| 10 | `M5_M6` | -0.007 | -0.001 | -0.006 | +0.009 | +0.042 |
| 11 | `M9_M10` | -0.009 | -0.000 | -0.009 | -0.009 | -0.010 |
| 12 | `M7_M8` | -0.014 | -0.000 | -0.014 | -0.023 | -0.029 |
| 13 | `MSW` | -0.026 | -0.014 | -0.011 | -0.034 | -0.039 |
| | sum of single groups | +1.370 | +1.419 | -0.040 | +1.776 | +1.989 |
| | `all` at once | +1.308 | +1.323 | -0.040 | +1.759 | +2.016 |

## Mechanism probe: the bias mirror

`MT` mirrors `XMB`, a single 10 um card in the testbench wrapper that is not part of the layout. The probe splits `XMB` into two 5 um cards, the width of one drawn `MT` finger. It changes the testbench only; it is not a sizing proposal.

| Corner | Netlist | `td_a` (ns) | `td_b` (ns) | `td_c` (ns) |
|---|---|---|---|---|
| `ss/novdd/-40C/params:vdd_val=1.32` | schematic, 10 um reference | 0.817 | 1.070 | 1.210 |
| `ss/novdd/-40C/params:vdd_val=1.32` | device-only, 10 um reference | 2.319 | 2.950 | 3.173 |
| `ss/novdd/-40C/params:vdd_val=1.32` | device-only, 2 x 5 um reference | 1.635 | 2.095 | 2.288 |
| `ss/novdd/-40C/params:vdd_val=1.32` | schematic, 2 x 5 um reference | 0.660 | 0.872 | 1.000 |
| `ss/novdd/-40C/params:vdd_val=1.08` | schematic, 10 um reference | 0.811 | 1.277 | 1.662 |
| `ss/novdd/-40C/params:vdd_val=1.08` | device-only, 10 um reference | 2.119 | 3.036 | 3.677 |
| `ss/novdd/-40C/params:vdd_val=1.08` | device-only, 2 x 5 um reference | 1.518 | 2.250 | 2.809 |
| `ss/novdd/-40C/params:vdd_val=1.08` | schematic, 2 x 5 um reference | 0.681 | 1.110 | 1.484 |

Tail current of `MT` alone at 20 uA bias (`ss/novdd/-40C/params:vdd_val=1.32`, DC):

| Mirror reference | VDS (V) | one 40 um card (uA) | eight 5 um cards (uA) |
|---|---|---|---|
| 10 um | 0.2 | 137.15 | 44.19 |
| 10 um | 0.6 | 180.45 | 65.28 |
| 2 x 5 um | 0.2 | 181.41 | 65.02 |
| 2 x 5 um | 0.6 | 233.67 | 92.7 |

## Diffusion-sharing estimate (an estimate, not a layout result)

Assumption, relative to the **currently drawn** values (fingers already share diffusion inside each island): every drain and source terminal of the group's fingers takes the shared-half value, `AS = AD = W_finger * 0.25 um`, `PS = PD = W_finger + 0.5 um`. Shared terminals are unchanged; an unshared end strip goes from `W_finger * 0.5 um` and `2 * W_finger + 1 um` to half its area. This is the scenario that shares the most end diffusion. It is not a bound on the timing gain: the delay response has mixed signs, and other subsets of groups were not all measured. It does not check that a neighbour on the same net is placeable, keeps finger count and width, and ignores the change in routing RC and in matching (matched islands are deliberately not merged today).

| Group (rank order) | `td_a` gain at `ss` 1.32 V | `td_b` gain at `ss` 1.32 V | `td_c` gain at `ss` 1.32 V | `td_a` gain at `ss` 1.08 V | `td_b` gain at `ss` 1.08 V | `td_c` gain at `ss` 1.08 V |
|---|---|---|---|---|---|---|
| `MT` | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| `M1_M2` | +0.023 | +0.026 | +0.027 | +0.022 | +0.030 | +0.035 |
| `M3_M4` | +0.022 | +0.034 | +0.035 | +0.022 | +0.020 | +0.024 |
| `MIAP_MIBP` | +0.005 | +0.004 | +0.003 | +0.006 | +0.003 | +0.002 |
| `MIAN_MIBN` | +0.003 | +0.002 | +0.002 | +0.003 | +0.002 | +0.001 |
| `MNAP2_MNBP2` | +0.004 | +0.003 | +0.003 | +0.005 | +0.005 | +0.005 |
| `MNAP1_MNBP1` | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| `MNAN1_MNBN1` | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| `MNAN2_MNBN2` | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| `M5_M6` | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| `M9_M10` | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| `M7_M8` | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 | +0.000 |
| `MSW` | -0.004 | -0.003 | -0.002 | -0.005 | -0.002 | +0.001 |
| `MT+M1_M2+M3_M4` together | +0.044 | +0.060 | +0.062 | +0.044 | +0.050 | +0.059 |
| `all` groups | +0.051 | +0.066 | +0.067 | +0.054 | +0.059 | +0.068 |

## Controls

The restore grid runs as hand-composed decks. Its unmodified and fully restored variants were compared with the `klt sim` corner-request legs at both corners (largest difference over the three delays):

| Corner | Deck variant | Leg | max difference (ns) |
|---|---|---|---|
| `ss/novdd/-40C/params:vdd_val=1.32` | `base` | `devonly` | 0.00000 |
| `ss/novdd/-40C/params:vdd_val=1.32` | `all.both` | `schematic` | 0.00000 |
| `ss/novdd/-40C/params:vdd_val=1.32` | `all.fingers` | `fingers24_drawnjunc` | 0.00000 |
| `ss/novdd/-40C/params:vdd_val=1.32` | `all.junctions` | `fingers64_schjunc` | 0.00000 |
| `ss/novdd/-40C/params:vdd_val=1.08` | `base` | `devonly` | 0.00000 |
| `ss/novdd/-40C/params:vdd_val=1.08` | `all.both` | `schematic` | 0.00000 |
| `ss/novdd/-40C/params:vdd_val=1.08` | `all.fingers` | `fingers24_drawnjunc` | 0.00000 |
| `ss/novdd/-40C/params:vdd_val=1.08` | `all.junctions` | `fingers64_schjunc` | 0.00000 |

## Output-transition checks

A delay is used only if its channel reads <= 0.1 before the input flip and >= 0.9 at the end (`d<x>_first`, `d<x>_end`), for every leg and deck unit. Rejected or unchecked delays show as "no value" and drop out of comparisons and rankings: 45 rejected.

| Leg | Corner | Delay | Reason | first | end |
|---|---|---|---|---|---|
| `full_pex` | `tt/novdd/-40C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `tt/novdd/-40C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `tt/novdd/-40C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 0.999998 | 1.0 |
| `full_pex` | `tt/novdd/27C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `tt/novdd/27C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 0.999993 | 1.0 |
| `full_pex` | `tt/novdd/27C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `tt/novdd/125C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 0.99998 | 0.999997 |
| `full_pex` | `tt/novdd/125C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 0.999983 | 0.999997 |
| `full_pex` | `tt/novdd/125C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 0.999986 | 0.999997 |
| `full_pex` | `ff/novdd/-40C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `ff/novdd/-40C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `ff/novdd/-40C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `ff/novdd/27C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 0.999999 | 1.0 |
| `full_pex` | `ff/novdd/27C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 0.999999 | 1.0 |
| `full_pex` | `ff/novdd/27C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 0.999999 | 1.0 |
| `full_pex` | `ff/novdd/125C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 0.999972 | 0.999983 |
| `full_pex` | `ff/novdd/125C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 0.999989 | 0.999985 |
| `full_pex` | `ff/novdd/125C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 0.999989 | 0.999986 |
| `full_pex` | `ss/novdd/-40C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `ss/novdd/-40C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `ss/novdd/-40C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `ss/novdd/27C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 0.999998 | 1.0 |
| `full_pex` | `ss/novdd/27C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 0.999997 | 1.0 |
| `full_pex` | `ss/novdd/27C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 0.999997 | 1.0 |
| `full_pex` | `ss/novdd/125C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 0.999999 | 1.0 |
| `full_pex` | `ss/novdd/125C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 0.999999 | 1.0 |
| `full_pex` | `ss/novdd/125C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 0.999999 | 1.0 |
| `full_pex` | `fs/novdd/-40C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `fs/novdd/-40C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `fs/novdd/-40C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `fs/novdd/27C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `fs/novdd/27C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 0.999995 | 1.0 |
| `full_pex` | `fs/novdd/27C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `fs/novdd/125C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 0.999988 | 0.99999 |
| `full_pex` | `fs/novdd/125C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 0.99999 | 0.999991 |
| `full_pex` | `fs/novdd/125C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 0.999991 | 0.999992 |
| `full_pex` | `sf/novdd/-40C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 0.999997 | 1.0 |
| `full_pex` | `sf/novdd/-40C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 0.999996 | 1.0 |
| `full_pex` | `sf/novdd/-40C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 0.999996 | 1.0 |
| `full_pex` | `sf/novdd/27C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `sf/novdd/27C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `sf/novdd/27C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 0.999993 | 1.0 |
| `full_pex` | `sf/novdd/125C/params:vdd_val=1.08` | `td_c` | no low-to-high transition | 0.999985 | 1.0 |
| `full_pex` | `sf/novdd/125C/params:vdd_val=1.2` | `td_c` | no low-to-high transition | 1.0 | 1.0 |
| `full_pex` | `sf/novdd/125C/params:vdd_val=1.32` | `td_c` | no low-to-high transition | 1.0 | 1.0 |

## Per corner (ns)

| Corner | `td_a` sch / f64sj / f24dj / dev | `td_b` sch / f64sj / f24dj / dev | `td_c` sch / f64sj / f24dj / dev |
|---|---|---|---|
| `tt/novdd/-40C/params:vdd_val=1.08` | 0.695 / 1.734 / 0.685 / 1.707 | 1.044 / 2.476 / 1.024 / 2.424 | 1.258 / 2.880 / 1.230 / 2.814 |
| `tt/novdd/-40C/params:vdd_val=1.2` | 0.696 / 1.833 / 0.683 / 1.804 | 0.955 / 2.416 / 0.933 / 2.360 | 1.103 / 2.679 / 1.077 / 2.613 |
| `tt/novdd/-40C/params:vdd_val=1.32` | 0.715 / 1.956 / 0.702 / 1.925 | 0.930 / 2.509 / 0.907 / 2.450 | 1.045 / 2.700 / 1.019 / 2.635 |
| `tt/novdd/27C/params:vdd_val=1.08` | 0.707 / 1.474 / 0.697 / 1.452 | 1.035 / 2.093 / 1.014 / 2.049 | 1.221 / 2.413 / 1.194 / 2.357 |
| `tt/novdd/27C/params:vdd_val=1.2` | 0.710 / 1.560 / 0.698 / 1.536 | 0.963 / 2.052 / 0.942 / 2.005 | 1.106 / 2.285 / 1.080 / 2.230 |
| `tt/novdd/27C/params:vdd_val=1.32` | 0.732 / 1.672 / 0.719 / 1.645 | 0.947 / 2.138 / 0.925 / 2.089 | 1.064 / 2.327 / 1.038 / 2.272 |
| `tt/novdd/125C/params:vdd_val=1.08` | 0.718 / 1.214 / 0.709 / 1.197 | 1.022 / 1.702 / 1.002 / 1.667 | 1.188 / 1.955 / 1.162 / 1.911 |
| `tt/novdd/125C/params:vdd_val=1.2` | 0.722 / 1.279 / 0.711 / 1.260 | 0.972 / 1.683 / 0.951 / 1.647 | 1.112 / 1.891 / 1.086 / 1.847 |
| `tt/novdd/125C/params:vdd_val=1.32` | 0.748 / 1.369 / 0.736 / 1.347 | 0.966 / 1.756 / 0.945 / 1.718 | 1.089 / 1.945 / 1.064 / 1.901 |
| `ff/novdd/-40C/params:vdd_val=1.08` | 0.596 / 1.394 / 0.589 / 1.377 | 0.870 / 1.951 / 0.854 / 1.914 | 1.022 / 2.234 / 1.001 / 2.188 |
| `ff/novdd/-40C/params:vdd_val=1.2` | 0.604 / 1.501 / 0.595 / 1.481 | 0.816 / 1.964 / 0.800 / 1.925 | 0.935 / 2.162 / 0.916 / 2.117 |
| `ff/novdd/-40C/params:vdd_val=1.32` | 0.629 / 1.629 / 0.619 / 1.607 | 0.812 / 2.095 / 0.795 / 2.055 | 0.910 / 2.271 / 0.890 / 2.225 |
| `ff/novdd/27C/params:vdd_val=1.08` | 0.610 / 1.204 / 0.602 / 1.189 | 0.871 / 1.669 / 0.856 / 1.638 | 1.014 / 1.909 / 0.994 / 1.871 |
| `ff/novdd/27C/params:vdd_val=1.2` | 0.620 / 1.295 / 0.611 / 1.278 | 0.830 / 1.691 / 0.814 / 1.658 | 0.948 / 1.877 / 0.929 / 1.838 |
| `ff/novdd/27C/params:vdd_val=1.32` | 0.648 / 1.408 / 0.638 / 1.389 | 0.833 / 1.809 / 0.816 / 1.776 | 0.934 / 1.986 / 0.915 / 1.948 |
| `ff/novdd/125C/params:vdd_val=1.08` | 0.620 / 1.010 / 0.614 / 0.999 | 0.870 / 1.390 / 0.855 / 1.366 | 1.006 / 1.593 / 0.987 / 1.562 |
| `ff/novdd/125C/params:vdd_val=1.2` | 0.632 / 1.077 / 0.624 / 1.064 | 0.843 / 1.413 / 0.828 / 1.387 | 0.963 / 1.589 / 0.944 / 1.558 |
| `ff/novdd/125C/params:vdd_val=1.32` | 0.661 / 1.165 / 0.652 / 1.149 | 0.853 / 1.510 / 0.838 / 1.483 | 0.963 / 1.688 / 0.944 / 1.656 |
| `ss/novdd/-40C/params:vdd_val=1.08` | 0.811 / 2.159 / 0.796 / 2.119 | 1.277 / 3.101 / 1.252 / 3.036 | 1.662 / 3.766 / 1.624 / 3.677 |
| `ss/novdd/-40C/params:vdd_val=1.2` | 0.802 / 2.249 / 0.786 / 2.207 | 1.125 / 2.987 / 1.098 / 2.911 | 1.329 / 3.364 / 1.294 / 3.272 |
| `ss/novdd/-40C/params:vdd_val=1.32` | 0.817 / 2.363 / 0.800 / 2.319 | 1.070 / 3.033 / 1.041 / 2.950 | 1.210 / 3.265 / 1.176 / 3.173 |
| `ss/novdd/27C/params:vdd_val=1.08` | 0.826 / 1.826 / 0.812 / 1.793 | 1.254 / 2.641 / 1.228 / 2.581 | 1.535 / 3.113 / 1.498 / 3.035 |
| `ss/novdd/27C/params:vdd_val=1.2` | 0.819 / 1.902 / 0.803 / 1.867 | 1.130 / 2.527 / 1.103 / 2.462 | 1.315 / 2.836 / 1.280 / 2.759 |
| `ss/novdd/27C/params:vdd_val=1.32` | 0.835 / 2.006 / 0.818 / 1.969 | 1.087 / 2.564 / 1.058 / 2.496 | 1.227 / 2.785 / 1.192 / 2.708 |
| `ss/novdd/125C/params:vdd_val=1.08` | 0.836 / 1.474 / 0.824 / 1.450 | 1.219 / 2.117 / 1.192 / 2.067 | 1.437 / 2.449 / 1.401 / 2.386 |
| `ss/novdd/125C/params:vdd_val=1.2` | 0.830 / 1.532 / 0.816 / 1.505 | 1.131 / 2.037 / 1.104 / 1.986 | 1.300 / 2.293 / 1.267 / 2.232 |
| `ss/novdd/125C/params:vdd_val=1.32` | 0.850 / 1.620 / 0.834 / 1.590 | 1.102 / 2.073 / 1.075 / 2.020 | 1.244 / 2.284 / 1.211 / 2.222 |
| `fs/novdd/-40C/params:vdd_val=1.08` | 0.681 / 1.623 / 0.671 / 1.599 | 1.041 / 2.394 / 1.022 / 2.347 | 1.261 / 2.825 / 1.234 / 2.762 |
| `fs/novdd/-40C/params:vdd_val=1.2` | 0.676 / 1.717 / 0.665 / 1.691 | 0.945 / 2.300 / 0.925 / 2.248 | 1.097 / 2.580 / 1.071 / 2.518 |
| `fs/novdd/-40C/params:vdd_val=1.32` | 0.695 / 1.838 / 0.682 / 1.809 | 0.910 / 2.360 / 0.889 / 2.305 | 1.029 / 2.552 / 1.003 / 2.490 |
| `fs/novdd/27C/params:vdd_val=1.08` | 0.695 / 1.396 / 0.686 / 1.376 | 1.035 / 2.043 / 1.015 / 2.001 | 1.226 / 2.378 / 1.199 / 2.324 |
| `fs/novdd/27C/params:vdd_val=1.2` | 0.694 / 1.477 / 0.683 / 1.454 | 0.955 / 1.969 / 0.935 / 1.925 | 1.101 / 2.211 / 1.076 / 2.159 |
| `fs/novdd/27C/params:vdd_val=1.32` | 0.715 / 1.587 / 0.703 / 1.561 | 0.930 / 2.026 / 0.909 / 1.981 | 1.049 / 2.213 / 1.024 / 2.161 |
| `fs/novdd/125C/params:vdd_val=1.08` | 0.708 / 1.167 / 0.700 / 1.152 | 1.020 / 1.672 / 1.001 / 1.638 | 1.189 / 1.931 / 1.164 / 1.887 |
| `fs/novdd/125C/params:vdd_val=1.2` | 0.709 / 1.227 / 0.699 / 1.209 | 0.963 / 1.629 / 0.943 / 1.594 | 1.105 / 1.840 / 1.080 / 1.797 |
| `fs/novdd/125C/params:vdd_val=1.32` | 0.733 / 1.315 / 0.721 / 1.294 | 0.949 / 1.681 / 0.929 / 1.645 | 1.073 / 1.863 / 1.048 / 1.821 |
| `sf/novdd/-40C/params:vdd_val=1.08` | 0.713 / 1.861 / 0.701 / 1.831 | 1.047 / 2.571 / 1.025 / 2.515 | 1.254 / 2.950 / 1.226 / 2.880 |
| `sf/novdd/-40C/params:vdd_val=1.2` | 0.717 / 1.965 / 0.703 / 1.933 | 0.966 / 2.555 / 0.944 / 2.494 | 1.110 / 2.800 / 1.082 / 2.731 |
| `sf/novdd/-40C/params:vdd_val=1.32` | 0.737 / 2.092 / 0.723 / 2.058 | 0.951 / 2.677 / 0.927 / 2.614 | 1.063 / 2.874 / 1.036 / 2.805 |
| `sf/novdd/27C/params:vdd_val=1.08` | 0.724 / 1.569 / 0.712 / 1.544 | 1.038 / 2.161 / 1.016 / 2.114 | 1.220 / 2.467 / 1.192 / 2.408 |
| `sf/novdd/27C/params:vdd_val=1.2` | 0.729 / 1.660 / 0.716 / 1.633 | 0.975 / 2.156 / 0.952 / 2.107 | 1.114 / 2.380 / 1.087 / 2.322 |
| `sf/novdd/27C/params:vdd_val=1.32` | 0.753 / 1.774 / 0.739 / 1.745 | 0.967 / 2.266 / 0.944 / 2.214 | 1.083 / 2.463 / 1.056 / 2.405 |
| `sf/novdd/125C/params:vdd_val=1.08` | 0.733 / 1.273 / 0.723 / 1.255 | 1.028 / 1.747 / 1.007 / 1.710 | 1.192 / 1.995 / 1.166 / 1.949 |
| `sf/novdd/125C/params:vdd_val=1.2` | 0.740 / 1.342 / 0.728 / 1.321 | 0.985 / 1.752 / 0.963 / 1.714 | 1.123 / 1.959 / 1.097 / 1.913 |
| `sf/novdd/125C/params:vdd_val=1.32` | 0.767 / 1.434 / 0.754 / 1.410 | 0.987 / 1.842 / 0.965 / 1.802 | 1.109 / 2.040 / 1.083 / 1.994 |

## Batch jobs

| Run | Job | Runner klt | Client klt | Instance |
|---|---|---|---|---|
| devonly-nominal | `klt-sim-2f9c2f00041b` | 0.10.9 | 0.10.16.dev285+gf591fef18ab6 | c6i.4xlarge |
| fingers64_schjunc | `klt-sim-a5188f685e9a` | 0.10.9 | 0.10.16.dev285+gf591fef18ab6 | c6i.4xlarge |
| fingers24_drawnjunc | `klt-sim-5b30a756318c` | 0.10.9 | 0.10.16.dev285+gf591fef18ab6 | c7i.4xlarge |
| decks | `klt-sim-3fcf8982814b` | 0.10.9 | 0.10.16.dev285+gf591fef18ab6 | c6i.4xlarge |
| combo | `klt-sim-7a84d74e8ce9` | 0.10.9 | 0.10.16.dev454+g230a4c88fe52 | c6i.4xlarge |
