# Smart Traffic — jumeau numérique d'un carrefour, piloté par une IA

## Idée
On veut mieux régler les feux d'un **vrai** carrefour. On ne teste pas une IA directement dans la rue :
on **mesure** le trafic réel (caméra + YOLO), on le **reproduit** dans un jumeau numérique (OpenStreetMap + SUMO),
on y **entraîne et compare** l'IA, puis on la **déploie** sur le feu (MQTT → ESP32), **supervisé** par Node-RED.
Valeur ajoutée : moins d'attente, prouvée par des chiffres dans le jumeau **avant** le déploiement, sans risque.

## La chaîne (chaque brique alimente la suivante)
```
🎥 Caméra ─► 🧠 YOLO ─► demande mesurée (véhicules par axe, piétons)
                              │
🗺️ OpenStreetMap ─► carrefour réel ─► 🚗 SUMO (jumeau) ◄─┘
                                          │  l'IA apprend ici (entropie croisée), comparée au temps fixe
                                          ▼
                                   🤖 IA (modèle validé) ─ décide les feux chaque seconde
                                          │
                       📡 MQTT / Mosquitto (QoS 0 mesures, QoS 1 ordres, testament)
                    ┌─────────────────────┼──────────────────────┐
                    ▼                     ▼                      ▼
              💡 ESP32 (LED)       📊 Node-RED (supervision,   🎬 3D : vue du jumeau
              chien de garde,       alertes, urgence, QoS)     + vraie vidéo à côté
              verrou de sécurité
```

| Brique | Rôle | Pourquoi elle est nécessaire |
|---|---|---|
| YOLO | capteur : compte véhicules et piétons | remplace des capteurs au sol coûteux |
| OpenStreetMap | géométrie réelle (voies, branches) | le jumeau ressemble au vrai carrefour |
| SUMO | moteur du jumeau, rejoue la demande mesurée | banc d'essai sans risque, indicateurs objectifs |
| IA | décide couleur et durée des feux | apprise et prouvée meilleure dans SUMO |
| 3D (Three.js) | vue du jumeau à côté de la vidéo réelle | validation visuelle, communication |
| MQTT | colonne vertébrale entre capteur, IA, feu, supervision | léger, découplé, QoS adaptée à chaque message |
| ESP32 | le feu physique | exécute, reste sûr seul (tout rouge si liaison perdue) |
| Node-RED | poste de l'opérateur | voir, être alerté, reprendre la main |

## L'IA
- **Ce qu'elle observe** : files et présence sur chaque axe (mesurées dans le jumeau ou par la caméra), attente
  du premier véhicule, piétons en attente.
- **Ce qu'elle décide** : garder le vert, passer à l'autre axe, ou ouvrir une phase piétons — dans une machine à
  états sûre (vert minimum, jaune, tout-rouge, jamais deux verts incompatibles).
- **Comment elle apprend** : recherche de politique par **entropie croisée** dans SUMO. Des dizaines de réglages
  sont essayés sur le carrefour OSM avec la demande de la vidéo ; récompense = − (véhicules arrêtés + 0,5 × piétons
  en attente) ; on garde l'élite et on recommence. Le modèle est enregistré dans `models/ia_feux.json`.
- **Validation** : comparaison temps fixe / adaptatif manuel / IA sur des graines **non vues** à l'apprentissage.

## Deux modes
1. **Étude** : vidéo → YOLO → SUMO (carrefour OSM) → apprentissage et comparaison de l'IA.
2. **Exploitation** : l'IA validée pilote les feux ; décisions en MQTT vers l'ESP32 et Node-RED ; le jumeau et la 3D
   tournent en parallèle pour la surveillance.

## Limites (honnêtes)
- Une caméra de quelques secondes ou minutes : la demande est rejouée en boucle.
- Les directions précises des véhicules ne sont pas transférées au carrefour OSM (seulement les arrivées par axe).
- YOLO (COCO) n'a pas de classe « ambulance ».
- L'IA est apprise en simulation : le passage au réel demanderait une validation sur site.
