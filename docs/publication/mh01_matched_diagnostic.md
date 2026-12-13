# MH01 matched clean replay diagnostic

Follow-up to #179. The failed full replay and the earlier smoke differ in both bag construction and start offset. Predeclare a 2 x 2 training-only diagnostic: original sensor-only copy (original ROS1 bytes and record times) versus ASL reconstructed bag, each at 0 and 40 seconds bag start. Same pinned OpenVINS revision, config, patch, runtime and adapter within the job. No GT topics or GT arguments in estimator replay. GT is used only downstream for trajectory evaluation.

Audit ordered per-topic counts, header times, bag record times, decoded grayscale pixels and six IMU channels. Original sensor-only copy must reproduce the observed stream. Preserve all four results, including unsuccessful runs. Bag start is relative to each bag's record origin; inspect actual time coverage before interpreting comparisons. Bag construction may change message ordering and other metadata, so this design does not isolate a particular timing mechanism or guarantee exact determinism. ATE values may cover different intervals; common-interval review is required before causal interpretation.

This is exploratory diagnosis on the previously registered train sequence, not a revised protocol, timing acceptance, model fitting, test access or corpus extension. No automated best-cell selection; preserve the negative result and six-sequence corpus unchanged.
