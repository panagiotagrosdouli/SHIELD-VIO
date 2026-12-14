<div align="center">

# SHIELD-VIO

## Ενδοσκόπηση Εκτιμητή, Βαθμονομημένη Πρόβλεψη Αποτυχίας και Προστατευτική Πλοήγηση για Visual–Inertial Autonomy

**English:** [README.md](README.md) · **Ελληνικά**

</div>

<p align="center"><img src="assets/readme/shield_vio_pipeline_v2.svg" alt="Ερευνητική αρχιτεκτονική SHIELD-VIO" width="100%" /></p>

<p align="center"><em>Εννοιολογικό research overview. Τα evidence panels του repository είναι Synthetic Validation και δεν αποτελούν hardware ή formal-safety απόδειξη.</em></p>

## Πραγματικά βίντεο ROS 2 simulation

**Επιβεβαιωμένη αυτόνομη κίνηση (stereo SLAM):** 0,921 m πραγματικής μετατόπισης, 11 κόμβοι SLAM, επιτυχής στόχος Nav2. [Εκτέλεση CI](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49264479045) · [Αρχικό βίντεο](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49264479045/artifacts/16738289957).

[![Επιτυχής αυτόνομη πλοήγηση](https://raw.githubusercontent.com/panagiotagrosdouli/SHIELD-VIO/simulation-media/ros2-autonomous-preview.gif)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-autonomous.mp4)

[Πλήρες βίντεο επιτυχούς αποστολής](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-autonomous.mp4). Δεν αποτελεί ακόμη επικύρωση OpenVINS ή συγκριτική απόδειξη SHIELD.

Καταγραφή της πραγματικής οθόνης Gazebo Harmonic, ROS 2 Jazzy, RViz2 και SHIELD Control Panel.

| Ζωντανό SLAM και Gazebo | Στόχος Nav2 και επιτήρηση SHIELD |
|---|---|
| [![Πραγματικό Gazebo και RViz2](https://raw.githubusercontent.com/panagiotagrosdouli/SHIELD-VIO/simulation-media/ros2-desktop-preview.gif)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-desktop.mp4) | [![Πραγματικός στόχος Nav2](https://raw.githubusercontent.com/panagiotagrosdouli/SHIELD-VIO/simulation-media/ros2-nav2-preview.gif)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-nav2.mp4) |
| [Πλήρες MP4 (3:20)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-desktop.mp4) · [Αρχικό artifact](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49262797168/artifacts/16739391570) | [Πλήρες MP4 (4:09)](https://github.com/panagiotagrosdouli/SHIELD-VIO/blob/simulation-media/ros2-nav2.mp4) · [Αρχικό artifact](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/49263764641/artifacts/16740735232) |

Πρόκειται για διαγνωστικές καταγραφές, όχι επιβεβαιωμένη αυτόνομη πλοήγηση. Στη δεύτερη εκτέλεση ενεργοποιήθηκε το Nav2 και στάλθηκε στόχος, αλλά δεν παρατηρήθηκε μετατόπιση. Οι προεπισκοπήσεις GIF προέρχονται από τα πραγματικά MP4. [Οδηγίες εκκίνησης ROS 2](shield_vio/ros2/README.md).

## Περίληψη

Το **SHIELD-VIO** είναι ένα reproducible research framework που εξετάζει πώς ένα visual–inertial estimator μπορεί να αναγνωρίζει έγκαιρα ότι η εκτίμηση κατάστασης γίνεται αναξιόπιστη, να ποσοτικοποιεί τον κίνδυνο επικείμενης αποτυχίας και να προστατεύει τη downstream πλοήγηση πριν το localization failure γίνει safety-critical.

Η αρχιτεκτονική συνδέει πραγματικό feature tracking, bias-aware IMU preintegration, 15-state error-state EKF, consistency diagnostics, failure detectors, calibration και conformal bounds, domain-shift detection και stateful navigation shield.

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

## Τρέχουσα ερευνητική τεκμηρίωση — 10 Δεκεμβρίου 2026

| Στάδιο | Αποτέλεσμα | Τεκμηρίωση |
|---|---|---|
| EuRoC stereo OpenVINS development corpus | 6/6 έγκυρα ζεύγη clean/noise, 12 runs | [Recovered corpus audit](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48510951153) |
| Έλεγχος ιστορικών receipts | 6/6, μηδέν blockers | [Provenance audit](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48648761194) |
| Νέα επαλήθευση stereo πηγών | 6/6 με καταχωρισμένα SHA-256 για cam0/IMU και cam1 | [MH_02](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48644992321) · [Υπόλοιπες πέντε](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48650264579) |
| Χρονική εφικτότητα νέου σχεδιασμού | 42/42 συνθήκες σε clean references | [Timing audit](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48639761539) |
| Bias-drift pilot | Δεύτερη απόπειρα επιτυχής: 1 degraded event, 0 clean events, επιτυχείς έλεγχοι και στους πέντε ορίζοντες | [Pilot](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48641252275) |
| Διευρυμένη μήτρα | Workflow στο main, ζητήθηκε ενεργοποίηση υπό υποχρεωτικό έλεγχο του artifact | [PR #158](https://github.com/panagiotagrosdouli/SHIELD-VIO/pull/158) |

### Περιγραφικά αποτελέσματα V3 για ορίζοντα πρόβλεψης 2 s

| Partition | Sequences | Θετικά επιλέξιμα παράθυρα | Αρνητικά επιλέξιμα παράθυρα | Συμβάντα αποτυχίας |
|---|---|---:|---:|---:|
| Train | MH_02_easy, V1_01_easy | 120 | 5.565 | 3 |
| Calibration | MH_03_medium, V1_02_medium | 80 | 4.987 | 2 |
| Validation | V2_01_easy, V2_02_medium | 120 | 5.917 | 3 |
| **Σύνολο (περιγραφικό)** | **6** | **320** | **16.469** | **8** |

Όλα τα συμβάντα και τα θετικά παράθυρα εμφανίζονται στη συνθήκη IMU noise. Τα 16.789 επιλέξιμα παράθυρα είναι χρονικά συσχετισμένα, όχι ανεξάρτητες παρατηρήσεις. Η επαλήθευση των fallback πηγών δεν αποδεικνύει ταυτότητα με το επίσημο ETH archive. Η ακολουθία V1_02 απαιτούσε χωριστά τεκμηριωμένο recovery λόγω ενός terminal unpaired frame της cam1.

### Επόμενη πειραματική φάση

Ο [καταχωρισμένος σχεδιασμός](configs/paper/stereo_diversity_plan.yaml) συνδυάζει 6 development sequences με 7 IMU perturbations (τέσσερις συνθήκες noise, bias drift, scale factor και axis failure). Οι 42 συνθήκες προβλέπουν έως 84 clean/degraded estimator executions με μέγιστο δύο παράλληλα jobs. Τα επαναλαμβανόμενα clean controls δεν αποτελούν ανεξάρτητες επαναλήψεις. Προϋπόθεση ενεργοποίησης είναι η επιτυχής επικύρωση του bounded pilot και των πέντε οριζόντων 0.5, 1, 2, 3 και 5 s.

Δεν έχει εγκριθεί πραγματική εκπαίδευση predictor, δεν έχουν ανοιχτεί held-out δεδομένα και δεν τεκμηριώνονται ακόμη οι υποθέσεις H1–H5. Βλ. [αναλυτική πρόοδο](MASTER_PROGRESS.md), [πειραματικό πρωτόκολλο](docs/publication/EXPERIMENTAL_DESIGN_V1.md) και [ταυτότητα stereo πηγών](docs/publication/development_stereo_cam1_identity.md).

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
| EuRoC stereo OpenVINS | Exploratory development evidence (6/6 pairs) |
| TUM-VI / held-out evaluation | Pending |
| ROS 2 / hardware | Validation Required |

## Περιορισμοί

- Δεν έχει ολοκληρωθεί production-quality integrated VIO backend.
- Έχουν εκτελεστεί exploratory EuRoC development replays· η διευρυμένη μήτρα και η confirmatory αξιολόγηση EuRoC/TUM-VI εκκρεμούν.
- Ο logistic detector δεν έχει επικυρωθεί σε πραγματικά failure δεδομένα· απαιτείται αξιολόγηση επάρκειας συμβάντων και ελέγχου της σύγχυσης από την πειραματική συνθήκη πριν από fitting.
- Conformal coverage εξαρτάται από calibration assumptions.
- Loop closure, relocalization, ROS 2, simulation και hardware execution είναι ελλιπή.
- Η navigation shield είναι supervisory research logic και όχι formally verified controller.

## Αναπαραγωγή του development design (χωρίς replay ή fitting)

```bash
python -m scripts.plan_stereo_diversity --output results/diversity_plan.json
```

Για την πραγματική εκτέλεση χρησιμοποιούνται τα [stereo development workflow](.github/workflows/openvins-stereo-development.yml), [bounded pilot workflow](.github/workflows/openvins-diversity-pilot.yml) και [recovered-corpus audit](.github/workflows/recovered-stereo-matrix-audit.yml). Ο planner δεν εκτελεί estimator και δεν χρησιμοποιεί held-out δεδομένα.

## Υπεύθυνη χρήση

Το SHIELD-VIO δεν πρέπει να χρησιμοποιείται ως αυτόνομος μηχανισμός ασφάλειας πραγματικού οχήματος ή ρομπότ χωρίς ανεξάρτητη επικύρωση, fail-safe control και domain-specific certification.
