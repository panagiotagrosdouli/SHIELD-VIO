# SHIELD-VIO: Ασφαλής Οπτικο-Αδρανειακή Οδομετρία

Το SHIELD-VIO μελετά πώς ένα σύστημα Visual-Inertial Odometry μπορεί να ανιχνεύει πότε η εκτίμηση κατάστασης γίνεται αναξιόπιστη και να προστατεύει την πλοήγηση από μη ασφαλείς αποτυχίες αντίληψης.

Το αποθετήριο είναι ερευνητικό πρωτότυπο. Δεν δηλώνει state-of-the-art αποτελέσματα και δεν αναφέρει benchmark αριθμούς χωρίς αναπαραγώγιμα πειράματα.

## Κανονικό ελληνικό README

Για την πλήρη και ενημερωμένη περιγραφή, δείτε το [README_GR.md](README_GR.md), το οποίο καλύπτει την επιστημονική διατύπωση, τα υλοποιημένα στοιχεία και τα όρια των διαθέσιμων τεκμηρίων.

Η υλοποίηση παραμένει ερευνητικό πρωτότυπο. Η απόκλιση του εσωτερικού stereo ESKF δεν έχει επιλυθεί. Το OpenVINS είναι ανεξάρτητο εξωτερικό backend και τα αποτελέσματά του δεν επικυρώνουν τον εσωτερικό estimator. Τα native ROS 2 Jazzy, Gazebo Harmonic και Nav2 packages εκκρεμούν.

Δείτε το [IMPLEMENTATION_STATUS.md](IMPLEMENTATION_STATUS.md) για ελεγμένες εντολές, test results και ακριβή κατάλογο εκκρεμοτήτων.

## Εκκίνηση

```bash
python -m pip install -e '.[dev]'
pytest -q
python scripts/run_synthetic_experiment.py --scenario nominal --seed 7
python scripts/make_demo_gif.py
```
