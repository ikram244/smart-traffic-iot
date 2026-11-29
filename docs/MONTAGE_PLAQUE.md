# Montage sur la plaque d'essai — trou par trou

Dessin : `docs/montage_plaque.png`. Simulation : `firmware/wokwi/` (voir en bas).

**Notation** : `c5` = ligne **c**, colonne **5**. Les 5 trous d'une même colonne d'une moitié (a–e ou f–j)
sont reliés. Les feux du haut utilisent les lignes **a à e**, ceux du bas les lignes **f à j**.
**+** = patte longue de la LED, **−** = patte courte. La patte longue est toujours à **gauche**.

## Feu 2A — voie 2, haut-gauche (colonnes 5 à 12, lignes a–e)
| Élément | Trous |
|---|---|
| LED rouge | + **c5**, − **c6** |
| LED orange | + **c7**, − **c8** |
| LED verte | + **c9**, − **c10** |
| Fil depuis **D4** (rouge) | **d5** |
| Fil depuis **D18** (orange) | **d7** |
| Fil depuis **D19** (vert) | **d9** |
| Petit fil A | **a6 → a8** |
| Petit fil B | **b8 → b10** |
| Résistance 220 Ω | **e10 → e12** |
| Fil de masse | **a12 → rail (−) du haut** |

## Feu 1B — voie 1, haut-droite (colonnes 37 à 44, lignes a–e)
| Élément | Trous |
|---|---|
| LED rouge | + **c37**, − **c38** |
| LED orange | + **c39**, − **c40** |
| LED verte | + **c41**, − **c42** |
| Fil depuis **D23** (rouge) | **d37** |
| Fil depuis **D22** (orange) | **d39** |
| Fil depuis **D21** (vert) | **d41** |
| Petit fil A | **a38 → a40** |
| Petit fil B | **b40 → b42** |
| Résistance 220 Ω | **e42 → e44** |
| Fil de masse | **a44 → rail (−) du haut** |

## Feu 1A — voie 1, bas-gauche (colonnes 5 à 12, lignes f–j)
| Élément | Trous |
|---|---|
| LED rouge | + **h5**, − **h6** |
| LED orange | + **h7**, − **h8** |
| LED verte | + **h9**, − **h10** |
| Fil depuis **D33** (rouge) | **g5** |
| Fil depuis **D25** (orange) | **g7** |
| Fil depuis **D32** (vert) | **g9** |
| Petit fil A | **j6 → j8** |
| Petit fil B | **i8 → i10** |
| Résistance 220 Ω | **f10 → f12** |
| Fil de masse | **j12 → rail (−) du bas** |

## Feu 2B — voie 2, bas-droite (colonnes 37 à 44, lignes f–j)
| Élément | Trous |
|---|---|
| LED rouge | + **h37**, − **h38** |
| LED orange | + **h39**, − **h40** |
| LED verte | + **h41**, − **h42** |
| Fil depuis **D26** (rouge) | **g37** |
| Fil depuis **D27** (orange) | **g39** |
| Fil depuis **D13** (vert) | **g41** |
| Petit fil A | **j38 → j40** |
| Petit fil B | **i40 → i42** |
| Résistance 220 Ω | **f42 → f44** |
| Fil de masse | **j44 → rail (−) du bas** |

## Masse commune
| Fil | De → vers |
|---|---|
| GND de l'ESP32 | broche **GND** → **rail (−) du haut**, colonne 1 |
| Liaison des rails | **rail (−) du haut** → **rail (−) du bas** (à l'extrémité droite) |
| Si la ligne bleue est coupée au milieu | un petit fil de chaque côté de la coupure, sur chaque rail (−) |

L'ESP32 n'est pas sur cette plaque : posez-le à côté (ou sur une 2e plaque) et utilisez des fils
**mâle-femelle** depuis ses broches (mâle-mâle s'il est sur une plaque).
Le rail (+) n'est pas utilisé.

## Ordre conseillé
1. USB débranché. 2. Fil GND → rail (−) du haut, puis liaison des deux rails (−).
3. Feu 2A complet (LED, fils A/B, résistance, masse, 3 fils de broche). 4. Brancher l'USB, téléverser :
   au démarrage, le rouge, l'orange puis le vert de la voie 2 doivent s'allumer 0,4 s chacun.
5. USB débranché, monter 1B, 1A, 2B de la même façon, en testant à chaque fois.

## Simulation dans Wokwi (gratuit, dans le navigateur)
1. Ouvrir https://wokwi.com/projects/new/esp32
2. Onglet **sketch.ino** : tout remplacer par le contenu de `firmware/wokwi/sketch.ino`.
3. Onglet **diagram.json** : tout remplacer par le contenu de `firmware/wokwi/diagram.json`.
4. Onglet **Library Manager** (ou flèche à côté des onglets → *New file* `libraries.txt`) : ajouter **PubSubClient**.
5. Bouton vert ▶ : test de démarrage (chaque couleur 0,4 s) puis cycle automatique ; messages dans le moniteur série.

Dans Wokwi, les LED sont reliées directement à l'ESP32, sans plaque : la simulation vérifie quelle broche
allume quelle LED et le programme ; la position sur la plaque réelle suit les tableaux ci-dessus.
