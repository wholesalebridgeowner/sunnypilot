# RAM Pilot — autonomous highway passing research handoff

Date: 2026-11-30
Status: Research proposal only; no implementation or deployment authorized.

## Owner request
Investigate fully automated highway passing: the driver-assistance system would independently identify a passing opportunity, signal, change lanes, pass a slower vehicle, and return when safe, without a driver-initiated turn signal. The driver must remain attentive and responsible. This is an aspirational capability, not a validated feature.

## Known project context
- 2021 Ram 1500 EcoDiesel; Comma Two; Sunnypilot staging-TICI and WD-40 model previously reported. Verify actual installed revision from existing records before drawing conclusions.
- Prior observations: steering torque limitations on curves, mild lateral oscillation, occasional bike-lane boundary confusion, and worse jitter with neural-network steering (subsequently disabled).
- Preserve the existing standing instruction from Nov 21: read-only analysis and advice; no vehicle software changes or deployment. The Nov 30 request authorizes this documentation handoff only.
- Owner is currently driving. Do not request interactive tests, configuration changes, SSH access, reboots, or other driver interaction.

## Research questions
1. What driver-initiated lane-change functionality is actually supported by the installed version, and what limitations are documented? Review existing upstream documentation and the repository without modifying code.
2. What validated surrounding-vehicle perception is available? In particular, factory blind-spot warnings are not proof of adequate rear approach coverage. Verify the exact vehicle equipment, documented detection envelope, limitations, and evidence of any available richer perception data. Do not assume unverified signals are available.
3. What can existing recorded logs establish about lane ambiguity, steering limitations, adjacent-lane visibility and sensor uncertainty? Identify missing evidence rather than treating absence of a warning as evidence of a clear lane.
4. Review upstream Sunnypilot and other relevant open-source projects (CarrotPilot, FrogPilot) for documented research and safety limitations. Treat compatibility claims as unverified until checked.
5. Assess feasibility of retrospective, offline-only shadow evaluation using recorded data, including false-safe classifications, missed vehicles, uncertain lane identification and failure cases. No connection to vehicle actuation or live driving.
6. Identify applicable safety, legal and independent validation requirements before considering any real-world implementation. A qualified safety review and supervised closed-course validation would be prerequisites, not authorization to proceed.

## Deliverable for other sessions
A read-only feasibility report with source links, repository revision references, evidence, capability gaps, limitations, and a go/no-go assessment for further offline research. Separate confirmed facts from hypotheses. No code changes, safety bypasses, vehicle actuation, or deployment instructions. Keep existing driver monitoring and safety restrictions intact.

## Initial assessment
Existing driver-initiated lane change support is not equivalent to autonomous passing. The largest unresolved issue is validated adjacent-lane and rear-approach perception, compounded by the previously observed lane-boundary ambiguity and steering limitations. No autonomous passing readiness is established. The owner's requested end state is recorded here so future sessions can pick up the research without re-asking the question.
