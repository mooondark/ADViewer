# Advance Design 3D Viewer

🇫🇷 [🇬🇧](README_EN.md)

Visualiseur 3D pour les modèles Advance Design.

<img width="1920" height="1080" alt="image" src="https://github.com/user-attachments/assets/297a2363-af2c-457d-b449-40406fad8b49" />


## Fonctionnalités

- Visualisation 3D : 7 modes d'affichage (filaire, faces cachées, plein, profilés avec faces cachées ou rendu plein, Filaire 3D), projection perspective ou orthogonale
- Sélection d'objets (clic, sélection par fenêtre, inversion de la sélection)
- Contrôle modèle : détection des anomalies avant calcul (connexions manquantes, doublons, chevauchements, éléments quasi colinéaires ou trop courts, surfaces dégénérées, appuis manquants ou superposés), rapport filtrable et exportable (CSV, Markdown), symboles 3D semi-transparents par gravité, seuils réglables
- Boîte de coupe : isole une zone du modèle avec une boîte déplaçable à la souris, trace de la coupe en couleur
- Zoom fenêtre, vues standard (face, côté, dessus, isométrique)
- Extraction des propriétés
- Métré automatique
- Métré par matériau
- Résultats sur appuis (ponctuels, linéaires et surfaciques), résultats sur les voiles (torseurs) et sur les éléments filaires (diagrammes)
- Export des résultats des filaires au format .xlsx
- Export au format IFC
- Export au format HTML : un seul fichier, consultable dans un navigateur, hors connexion et sans le viewer
  - Contenu : le modèle tel qu'affiché, ou la sélection après confirmation (sans les charges, résultats, grille ni maillage ; les parois affichées sont exportées)
  - Navigation identique au viewer (orbite contrainte), boutons de vue avec les mêmes icônes
  - Propriétés au clic, masquage par type et par système (arborescence repliable), volets redimensionnables
  - Mesures de distance et d'angle entre nœuds (accrochage aux nœuds des éléments exportés), cotation dans la vue, valeurs dans les unités du viewer
- Filtrage / Isolation des élements
- Enregistrement au format .PNG (HD, Full HD, QHD, 4K ou multiplicateur de la taille de la vue)
- Arborescence des systèmes structuraux, avec sélection/isolation par système
- Statut du modèle (maillage, calcul éléments finis, expertise)
- Réglage de l'éclairage de la scène 3D
- Mode Navigation : caméra libre au clavier/souris
- Minicarte : vue 2D en incrustation avec indicateur de position/orientation de la caméra (flèche en bord de carte quand la caméra en sort) et emprise de la boîte de coupe
- Application en français et en anglais, thèmes clair et sombre
- Aide intégrée (menu « Aide ») : liste des contrôles et raccourcis, vérification des mises à jour

## Compilation

- Ajouter à la commande PyInstaller l'option `--add-data "html_viewer/viewer.bundle.js;html_viewer"` (visionneuse de l'export HTML).
- Le fichier `html_viewer/viewer.bundle.js` est versionné. La commande `cd html_viewer && npm install --ignore-scripts && npm run build` n'est nécessaire que pour modifier la visionneuse.

## Documentation

- [Historique des versions](CHANGELOG.md)

## Dernière version

[![GitHub release](https://img.shields.io/github/v/release/mooondark/ADViewer)](https://github.com/mooondark/ADViewer/releases)

**Attention, ce visualiseur nécessite l'utilisation de l'[API](https://github.com/Graitec-Group/advance-design-api) d'Advance Design**

**Une licence est également nécessaire afin de l'utiliser, et le logiciel AD2027 ou supérieur doit être installé**
