# Third-party car models

Parked cars in the neighbourhood (`car_kit.py` -> `library/props/car_m<model>_c<slot>.bgeo.sc`) are built from these
models, downloaded from Sketchfab via the Objaverse dataset. All are licensed **CC BY 4.0**
(https://creativecommons.org/licenses/by/4.0/). Changes made: re-scaled to real size, re-oriented, polygon-reduced to
~90k faces, materials replaced by the project's own procedural materials (texture colour baked into vertex colour),
body repainted in 8 colour / dirt variants.

| model | title | author | source |
|---|---|---|---|
| 0 | Tesla Model 3 | wintrez | https://sketchfab.com/3d-models/3a602469d7874d1397efa67182198705 |
| 1 | 2018 Honda Accord | roflowhale | https://sketchfab.com/3d-models/54c227442c4b42dfbaa25e474ad9d736 |
| 2 | Nissan Sentra B17 | Davidson (a0930582398) | https://sketchfab.com/3d-models/4e261bd2d93a438ebdabf8cc6b41cf58 |
| 3 | Chevrolet Malibu Premier 2022 | Type_S | https://sketchfab.com/3d-models/55aa80115ee04aa79c802f3baf454326 |
| 4 | Honda Civic Type R -98 | tiedtke | https://sketchfab.com/3d-models/b9604dd71c6546ec842702682019492a |
| 5 | 2015 Hyundai Tucson | razor24 | https://sketchfab.com/3d-models/7674a3bd168a451daf73fc0a33d39589 |
| 6 | Kia Sportage (SL 2011-2014) | farhad.Guli | https://sketchfab.com/3d-models/f15205a444fb42f7a2ebf6765a36026a |
| 7 | Volvo XC90 | Staks (staks.ru) | https://sketchfab.com/3d-models/10f799e0228d4720837b10746fb7669b |
| 8 | Dodge Ram 1500 | David_Holiday | https://sketchfab.com/3d-models/5b3898052ca64641ab1857a638551039 |

Source files: `third_party/cars/src/<uid>.glb` (not committed; re-download from the source pages).
