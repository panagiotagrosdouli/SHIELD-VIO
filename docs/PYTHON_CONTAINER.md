# Python-only reproducibility smoke

Build from a clean checkout: `docker build -t shield-vio:smoke .`. Run the tests without network: `docker run --rm --network none shield-vio:smoke python -m pytest -q`. Run the synthetic demo: `docker run --rm --network none shield-vio:smoke`. To preserve results, mount an output directory and pass an explicit output path.

The constraints file records versions observed in CI run 50006768249 (Python 3.11). It is not a cryptographic wheel lock and the base image tag is not pinned to a digest. The container job captures the installed environment and local image ID and checks the deterministic synthetic regression gate. Before a final scientific release, record the base image digest and lock all resolved distributions and hashes for the target platform. ROS 2/Gazebo/OpenVINS and real datasets are not included. No real-data or confirmatory claim follows from a container smoke pass.
