<div align="center">

# SHIELD-VIO

## Ενδοσκόπηση Εκτιμητή, Βαθμονομημένη Πρόβλεψη Αποτυχίας και Προστατευτική Πλοήγηση για Visual–Inertial Autonomy

**English:** [README.md](README.md) · **Ελληνικά**

</div>

<p align="center"><img src="assets/readme/shield_vio_pipeline_v2.svg" alt="Ερευνητική αρχιτεκτονική SHIELD-VIO" width="100%" /></p>

<p align="center"><em>Εννοιολογικό research overview. Τα evidence panels του repository είναι Synthetic Validation και δεν αποτελούν hardware ή formal-safety απόδειξη.</em></p>

## Περίληψη

Το **SHIELD-VIO** είναι ένα reproducible research framework που εξετάζει πώς ένα visual–inertial estimator μπορεί να αναγνωρίζει έγκαιρα ότι η εκτίμηση κατάστασης γίνεται αναξιόπιστη, να ποσοτικοποιεί τον κίνδυνο επικείμενης αποτυχίας και να προστατεύει τη downstream πλοήγηση πριν το localization failure γίνει safety-critical.

Η αρχιτεκτονική συνδέει πραγματικό feature tracking, bias-aware IMU preintegration, 15-state error-state EKF, consistency diagnostics, failure detectors, calibration και conformal bounds, domain-shift detection και stateful navigation shield.

## Κατάσταση υλοποίησης και επαλήθευσης — 2026-12-02

Το τρέχον branch περιλαμβάνει ελέγχους covariance και gravity/bias initialization για τον εσωτερικό ESKF, ROS 2 estimator/health path και headless runtime audit. Και τα 10 ROS packages έκαναν επιτυχές colcon build στο [Jazzy CI run 46973936529](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46973936529). Το επόμενο `colcon test` βήμα δεν εκτελέστηκε επειδή το workflow έκανε source λάθος install path· η διόρθωση εκτελείται στο [run 46974111218](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46974111218). Ένα επόμενο run εντόπισε ότι επτά ament_python packages δεν είχαν discoverable package tests. Προστέθηκαν package-level tests και pytest dependencies· το [run 46975520611](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46975520611) τα επαληθεύει. Η Gazebo runtime ροή και τα ROS μηνύματα δεν έχουν ακόμη επαληθευτεί. Δεν έγινε νέο πείραμα σε EuRoC ή TUM-VI και η απόκλιση του εσωτερικού estimator παραμένει ανεπίλυτη. Αναλυτική κατάσταση και εντολές: [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md).

| Υποσύστημα | Κατάσταση |
|---|---|
| Εσωτερικός ESKF και stereo pipeline | Ερευνητική υλοποίηση· αριθμητικά tests υπάρχουν· η ακρίβεια σε πραγματικά δεδομένα παραμένει ανεπίλυτη (**RED**) |
| OpenVINS | Υπάρχει αναπαραγώγιμο external replay workflow και αρχειοθετημένο smoke run· δεν επικυρώνει τον εσωτερικό ESKF |
| Πρόβλεψη αποτυχίας, calibration και navigation shield | Υπάρχουν ερευνητικά Python components και synthetic/software tests· δεν έχει επιβεβαιωθεί confirmatory protective utility |
| EuRoC και TUM-VI | Υπάρχουν protocol και split controls· εκκρεμεί η frozen multi-sequence confirmatory αξιολόγηση |
| Native ROS 2 Jazzy, Gazebo Harmonic, Nav2, Docker και RViz2 | Υλοποιήθηκαν· 10/10 packages έκαναν colcon build σε CI· package tests και simulator runtime εκκρεμούν |
| Τοπικοί έλεγχοι λογισμικού | 346 tests επιτυχή και 2 παραλειπόμενα τοπικά (το ROS lifecycle test παραλείπεται χωρίς rclpy)· στοχευμένο Ruff επιτυχές· ο συνολικός έλεγχος Black εξακολουθεί να εντοπίζει 162 υπάρχοντα αρχεία |

Δεν δημιουργήθηκαν νέα dataset figures, benchmark αποτελέσματα ή recordings στο πλαίσιο αυτού του ελέγχου.

## Ερευνητικό ερώτημα

> Πώς μπορεί ένα visual–inertial σύστημα να ανιχνεύει εγκαίρως απώλεια αξιοπιστίας και να ενεργοποιεί κατάλληλες προστατευτικές ή recovery actions υπό sensor degradation και domain shift;

## Ερευνητική ροή

```text
camera frames → feature tracking ┐
                                 ├→ 15-state ESKF
IMU stream → preintegration ─────┘
  → covariance / innovation consistency
  → visual και inertial health
  → failure prediction
  → probability calibration / conformal bounds
  → domain-shift state
  → navigation shield
  → speed limit / hold / relocalize / halt / emergency stop
```

## Επιστημονική διατύπωση

```math
x=\{p_{WI},v_{WI},q_{WI},b_a,b_g\}
```

```math
\delta x=[\delta p,\delta v,\delta\theta,\delta b_a,\delta b_g]^T.
```

```math
\mathrm{NIS}=\nu^TS^{-1}\nu,
\qquad
\mathrm{NEES}=e^TP^{-1}e.
```

Ένα diagnostic score δεν αντιμετωπίζεται ως πιθανότητα πριν από calibration.

## Υλοποιημένα στοιχεία

- Shi–Tomasi και pyramidal Lucas–Kanade feature tracking,
- forward–backward rejection και persistent tracks,
- bias-aware IMU preintegration και covariance propagation,
- 15-state ESKF με Joseph-form updates,
- deterministic visual και IMU degradations,
- rule-based και logistic failure detectors,
- Brier, NLL, ECE και split-conformal bounds,
- rolling domain-shift states,
- stateful shield με hysteresis, dwell behavior και emergency override.

```text
NORMAL → WARNING → SLOW_DOWN → HOLD_POSITION
       → RELOCALIZE_REQUESTED → HALT → EMERGENCY_STOP
```

## Αναπαραγωγή

```bash
git clone https://github.com/panagiotagrosdouli/SHIELD-VIO.git
cd SHIELD-VIO
python -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev]'
python scripts/run_all.py
ruff check shield_vio scripts tests
black --check .
pytest -q
```

```bash
python scripts/run_scenario_suite.py --num-seeds 20 --output results/scenario_suite
```

## Evidence boundaries

| Layer | Evidence |
|---|---|
| Feature frontend | Research Prototype |
| IMU preintegration | Analytical Unit Validation |
| 15-state ESKF | Numerical Invariant Validation |
| Failure prediction και calibration | Experimental |
| Domain-shift detection | Experimental |
| Navigation shield | Closed-loop Unit Validation |
| Multi-seed degradations | Synthetic Validation |
| EuRoC / TUM-VI | Υπάρχουν adapters, split/protocol υποδομή και επιμέρους smoke evidence· εκκρεμεί confirmatory αξιολόγηση πολλών ακολουθιών |
| ROS 2 / Gazebo / Nav2 | 10/10 ROS packages έκαναν colcon build στο Noble/Jazzy CI· το test step αρχικά εντόπισε λάθος install path και στη συνέχεια κενά package suites· έγιναν οι αντίστοιχες διορθώσεις/tests και το [CI run 46975520611](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/46975520611) τα επαληθεύει· Gazebo/Nav2 runtime εκκρεμεί |
| Hardware | Δεν εκτελέστηκε· απαιτεί ανεξάρτητη επικύρωση |

## Περιορισμοί

- Δεν έχει ολοκληρωθεί production-quality integrated VIO backend.
- Τα υπάρχοντα public-data runs είναι smoke/development evidence· δεν έχει ολοκληρωθεί το frozen multi-sequence confirmatory protocol.
- Η logistic detector δεν έχει benchmark σε πραγματικά failure data.
- Conformal coverage εξαρτάται από calibration assumptions.
- Το ROS 2 source έχει επαληθευτεί με επιτυχές 10-package build σε CI. Τα package tests, τα πραγματικά Gazebo sensor messages και οι Nav2 αποστολές δεν έχουν ακόμη επαληθευτεί· δεν εκτελέστηκαν hardware experiments.
- Η navigation shield είναι supervisory research logic και όχι formally verified controller.

## Υπεύθυνη χρήση

Το SHIELD-VIO δεν πρέπει να χρησιμοποιείται ως αυτόνομος μηχανισμός ασφάλειας πραγματικού οχήματος ή ρομπότ χωρίς ανεξάρτητη επικύρωση, fail-safe control και domain-specific certification.

## Native ROS 2 workspace

Το `ros2_ws/src/` περιέχει δέκα packages με custom messages/services/actions, lifecycle estimator/health/predictor/supervisor, TF2 και odometry, Gazebo robot/world με παραμετροποιήσιμες degradations, Nav2 protected/unprotected bringup, RViz2 και benchmark utilities. Οι παράμετροι replay είναι ενδεικτικές και πρέπει να αντικατασταθούν από checked calibration. Ο predictor δεν ξεκινά χωρίς checksum-verified calibrated models. Ακριβείς εντολές, έλεγχοι και pending εργασίες υπάρχουν στο [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md). Τα αποτελέσματα OpenVINS δεν αποτελούν επικύρωση του εσωτερικού ESKF.
