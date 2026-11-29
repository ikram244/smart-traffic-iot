"""Analyse vidéo : la vidéo d'un carrefour réel joue le rôle de la caméra (capteur).

detector.py       : détection des véhicules / piétons (YOLO si installé, sinon détection de mouvement OpenCV)
tracker.py        : suivi des objets d'une image à l'autre (pour compter chaque véhicule une seule fois)
zones.py          : zones de la vidéo (approches de l'axe A, de l'axe B, passages piétons)
video_analyzer.py : boucle d'analyse -> comptages par seconde (CSV, images annotées, MQTT)
"""
