# Vue 3D de SUMO (OpenSceneGraph)

La vue 3D est intégrée à `sumo-gui`, mais seulement dans la version **« extra »** de SUMO
(compilée avec OpenSceneGraph). Elle est qualifiée d'**expérimentale** par la documentation de SUMO :
pas de modèles de piétons, ralentissements avec beaucoup de véhicules.

## Installation (une fois)
1. Télécharger `sumo-win64extra-1.28.0.msi` (≈ 254 Mo) : https://sumo.dlr.de/releases/1.28.0/sumo-win64extra-1.28.0.msi
2. Lancer l'installateur, accepter les options par défaut (il met à jour la variable `SUMO_HOME`).
3. **Fermer complètement VS Code** puis le rouvrir (pour que les terminaux voient le nouveau `SUMO_HOME`),
   relancer Mosquitto et `python -m streamlit run app.py`.

## Utilisation
- Barre latérale → Simulation : cocher **Afficher dans SUMO-GUI** puis **Vue 3D dans SUMO-GUI**.
  (Si la case est grisée avec « 3D indisponible », l'application ne trouve pas la version extra : vérifier
  la ligne `SUMO_HOME` en bas de la barre latérale.)
- **Démarrer** : sumo-gui s'ouvre directement en 3D.
- Dans la fenêtre 3D : clic gauche + glisser = tourner, clic droit + glisser (ou molette) = zoom,
  clic molette + glisser = déplacer. Le bouton « 2D » de la barre d'outils de sumo-gui rouvre la vue 2D.

Le reste du projet (contrôleur, MQTT, ESP32, Node-RED) ne change pas : seule la fenêtre SUMO est en 3D.
