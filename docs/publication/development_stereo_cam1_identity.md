# Development stereo fallback cam1 identity

The six SHA-256 values below are **observed in logged acquisition receipts** from original matrix run [48503753343](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343), not independently rehashed archive bytes. In each job the existing cam0/IMU hash was reported as predeclared verified. The V1_02 job acquired the data but failed strict stereo pairing later; its observed cam1 hash agrees with the successful recovery run [48508011321](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48508011321) (job 149018747289). The MH_02 hash also agrees with the successful legacy regression [48641252212](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48641252212) (job 149491089833).

| Sequence | Acquisition job | Observed cam1 subset SHA-256 |
|---|---|---|
| MH_02_easy | [149004338911](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343/job/149004338911) | `66f76b85fe68b1b9cdf89a8354d24f7d8bc849ad74506d2daa8cbb9ef1156b27` |
| V1_01_easy | [149004339039](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343/job/149004339039) | `c3b2df8ecd564afef74e14a045356444d3fffb97564baee00e5190474ca8f19e` |
| MH_03_medium | [149012249149](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343/job/149012249149) | `8728dd938dbf1654de25662e9da50f563d57b06be4ee8d1572da8784316c7015` |
| V1_02_medium | [149012423830](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343/job/149012423830) | `103bbbf304d36e651249e21aad0ab9ec13fb0ea5fc3c3259f65dbdc9f112ce28` |
| V2_01_easy | [149012855821](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343/job/149012855821) | `078a19a2a4564b9ccc5bdb9721f9a67814913fe586c737af27200680b3eef7bd` |
| V2_02_medium | [149018819167](https://github.com/panagiotagrosdouli/SHIELD-VIO/actions/runs/48503753343/job/149018819167) | `c0ee1e5d21656bdd8fb188e5e699479e212a4c62a087eca63d85178c65a0ac72` |

The candidate registry freezes these observations for future fallback acquisition and rejects a different cam1 digest. Legacy monocular acquisition is unchanged. The previously frozen cam0/IMU subset is separate, and the optional primary Google Drive source still has its own independent checksum policy. This is a development mirror identity check, not ETH archive identity, not proof of whole-source reproducibility, and not permission to train or access held-out partitions. The first real verification of the new code is pending; all six future stereo acquisitions must verify their respective digest before corpus acceptance.
