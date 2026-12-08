# Changelog ADViewer

**⚠ La version minimale de l'API est 1.27.1 (version 2027.1) pour utiliser le viewer**

## À paraître

### FR
- Export HTML : option « Exporter également le rendu filaire », cochée par défaut. Depuis un mode profilés, deux boutons à droite de la page basculent entre profilés et faces cachées.
- Export HTML : option « Charges masquées à l'ouverture de la page », cochée par défaut : les cases de types de charges sont décochées au chargement.
- Outils de mesure Distance et Angle dans le viewer (onglet Outils, groupe CAO), accrochés aux nœuds.

### EN
- HTML export: "Also export the wireframe rendering" option, on by default. From a profiles mode, two buttons on the right of the page switch between profiles and hidden faces.
- HTML export: "Loads hidden when the page opens" option, on by default: the load type boxes are unchecked when the page loads.
- Distance and Angle measurement tools in the viewer (Tools tab, CAD group), snapping to nodes.

## 2.29

### FR
- Icônes d'export IFC et d'export PNG harmonisées avec celle d'export HTML.
- Export HTML : option « Exporter les charges » (Paramètres > Export et calcul > Export HTML), décochée par défaut. Les charges affichées sont exportées avec leurs valeurs, leurs types (ponctuelles, linéaires, surfaciques) et la branche Chargement de l'arbre.
- Export HTML : option « Exporter la grille », cochée par défaut, et type « Grille » décochable dans la page.

### EN
- IFC and PNG export icons made consistent with the HTML export one.
- HTML export: "Export loads" option (Settings > Export and calculation > HTML export), off by default. Displayed loads are exported with their values, their types (point, linear, surface) and the Loads branch of the tree.
- HTML export: "Export grid" option, on by default, and a "Grid" type that can be unchecked in the page.

## 2.28

### FR
- Page HTML : mesure d'une distance entre deux nœuds (dX, dY, dZ) et d'un angle entre trois nœuds, avec accrochage aux nœuds des éléments exportés (dont les ouvertures).
- Police Be Vietnam Pro intégrée (interface, vue 3D, exports HTML), sans installation sur la machine. Compilation : ajouter `--add-data "font;font"`.
- Correction : les messages des exports HTML et IFC ne s'affichent plus dans l'onglet Résultats (Journal et boîte de dialogue seulement).
- Paramètres de détection : champs alignés d'un groupe à l'autre, valeurs justifiées à droite, cases à cocher alignées à droite.
- Ruban : la largeur des boutons radio suit le texte (« Sombre » ne dépasse plus de sa zone).

### EN
- HTML page: measurement of a distance between two nodes (dX, dY, dZ) and of an angle between three nodes, with snapping to the nodes of exported elements (including openings).
- Be Vietnam Pro font bundled (interface, 3D view, HTML exports), no installation needed on the machine. Build: add `--add-data "font;font"`.
- Fix: HTML and IFC export messages no longer appear in the Results tab (Log and dialog only).
- Detection settings dialog: fields aligned across groups, values right-justified, checkboxes aligned on the right.
- Ribbon: radio button width follows the label ("Sombre" no longer overflows its area).

## 2.27

### FR
- Nouveau : export HTML (onglet Accueil > Export > HTML) : fichier autonome, consultable hors connexion, qui contient le modèle tel qu'affiché, ou la sélection après confirmation ; les charges, les résultats, la grille et le maillage ne sont pas exportés (les parois affichées le sont).
- Page HTML : navigation identique au viewer (orbite contrainte), boutons de vue avec ses icônes, propriétés au clic, masquage par type et par système (arborescence repliable), volets redimensionnables.
- Correction : quand un élément filaire sans géométrie précédait d'autres barres, décocher un système masquait des barres décalées.
- Correction : le double clic du milieu (ajuster) en vue de dessus ou de dessous ne produit plus une caméra invalide.

### EN
- New: HTML export (Home tab > Export > HTML): standalone file, viewable offline, containing the model as displayed, or the selection after confirmation; loads, results, grid and mesh are not exported (displayed load areas are).
- HTML page: same navigation as the viewer (constrained orbit), view buttons with its icons, properties on click, hiding by type and by system (collapsible tree), resizable panels.
- Fix: when a linear element without geometry came before other bars, unchecking a system hid shifted bars.
- Fix: middle double click (fit) in top or bottom view no longer produces an invalid camera.

## 2.26

### FR
- API : chargement, calcul éléments finis et export IFC refusés (avec message) si la version API < 1.27.1.
- Affichage : "Profilés + Faces cachées" par défaut (transparences 20 % et 0 %) ; le mode réglé est conservé au chargement.
- Performances : sélection au clic en modes Profilés environ 20 fois plus rapide, ou davantage, sur les gros modèles.
- Corrections : zoom fenêtre (perspective et rectangle coupé) ; adresse d'API saisie ignorée par l'export IFC sans session.

### EN
- API: loading, finite element calculation and IFC export refused (with a message) if API version < 1.27.1.
- Display: "Sections + hidden faces" by default (transparencies 20 % and 0 %); the selected mode is kept on load.
- Performance: click selection in Sections modes about 20 times faster, or more, on large models.
- Fixes: window zoom (perspective and clipped rectangle); typed API address ignored by IFC export without a session.

## 2.25

### FR
- Police : les textes de la vue 3D (informations, mode Navigation, étiquettes de diagrammes, repère) passent en Segoe UI, comme le reste de l'interface (Arial si la police est absente).
- Correction : en mode Profilés, cocher/décocher rapidement des systèmes lançait plusieurs constructions de géométrie en parallèle (barres de progression multiples, blocage possible) ; une seule tourne désormais, avec le dernier état.
- Performances : la préparation des modes Profilés et Filaire 3D est environ 30 fois plus rapide sur les gros modèles (passage dans le mode, masquage, isolation, filtres).

### EN
- Font: 3D view texts (information, Navigation mode, diagram labels, axes) now use Segoe UI like the rest of the interface (Arial if the font is missing).
- Fix: in Profiles mode, quickly checking/unchecking systems started several geometry builds in parallel (multiple progress bars, possible freeze); only one runs now, using the latest state.
- Performance: preparing the Profiles and 3D wireframe modes is about 30 times faster on large models (switching mode, hiding, isolating, filtering).

## 2.24

### FR
- Nouveau : grille sous le modèle, avec case « Afficher la grille » et pas X/Y réglables (onglet Paramètres > Vue 3D > Grille).
- Info-bulles et menus : coins arrondis et ombre.
- Unités : « m² » et « cm² » affichés avec l'exposant.
- Ruban en haut de la fenêtre (onglets Accueil, Vue, Sélection, Outils, Contrôle, Paramètres, Aide) : il remplace tous les menus (Fichier, Paramètres, Contrôle modèle, Aide), le volet Projet et les boutons de la carte Actions (curseurs de transparence inclus).
- Démarrage de l'application en fenêtre maximisée.
- Titre de la fenêtre : le nom du fichier .fto ouvert est affiché entre parenthèses.
- Correction : le message « Lecture du maillage FEM... » s'affichait sous forme de clé brute pendant le chargement.

### EN
- New: grid under the model, with a "Show grid" checkbox and X/Y steps (Settings tab > 3D view > Grid).
- Tooltips and menus: rounded corners and shadow.
- Units: "m²" and "cm²" shown with the superscript.
- Ribbon at the top of the window (Home, View, Selection, Tools, Check, Settings, Help tabs): it replaces all the menus (File, Settings, Model check, Help), the Project pane and the Actions card buttons (transparency sliders included).
- The application starts maximized.
- Window title: the name of the open .fto file is shown in parentheses.
- Fix: the "Reading FEM mesh..." message was shown as a raw key while loading.

## 2.23

### FR
- Correction : une charge ponctuelle sans position valide est ignorée au lieu de faire échouer le chargement du modèle.
- Correction : l'excentrement des tubes rectangulaires et ronds, des ronds pleins et des T dissymétriques est appliqué dans la vue 3D et l'export IFC (ils restaient centrés).
- Correction : les résultats des appuis ponctuels (déplacements, efforts, contraintes) s'affichent aussi avec l'interface en anglais (ils restaient vides).
- Qualité du code : lecture des charges et des sections, recalcul des unités, liste des résultats et vue 3D (visibilité, sélection, diagrammes) simplifiés et couverts par des tests, doublons supprimés ; tests ajoutés pour l'API, l'export IFC, le contrôle modèle, la boîte de coupe, la minicarte, le mode Navigation et les interactions de la vue 3D ; script `scripts/metrics.sh` (couverture et scores CRAP).

### EN
- Fix: a point load without a valid position is skipped instead of making the model load fail.
- Fix: section eccentricity of rectangular and circular tubes, solid rounds and asymmetric T sections is applied in the 3D view and IFC export (they stayed centered).
- Fix: point support results (displacements, forces, stresses) are shown with the English interface too (they stayed empty).
- Code quality: load and section reading, unit recalculation, results list and 3D view (visibility, selection, diagrams) simplified and covered by tests, duplicates removed; tests added for the API, IFC export, model check, clip box, minimap, Navigation mode and 3D view interactions; `scripts/metrics.sh` script (coverage and CRAP scores).

## 2.22

### FR
- Onglets du panneau latéral au style classique Windows : coins carrés légèrement arrondis, onglet actif surélevé, hauteur réduite.
- Onglet Systèmes : arbre à branches classiques (traits pointillés, boîtes +/-) et case à cocher par système pour masquer ses éléments dans la vue 3D.
- Onglet Systèmes : nouvelle branche Chargement (familles puis cas de charge, comme dans Advance Design) avec cases à cocher pour afficher ou masquer les charges par cas, info-bulles de comptage (charges ponctuelles, linéaires, surfaciques, déplacements imposés) et Sélectionner / Isoler au clic droit. Remplace la liste « Cas de charge » de l'onglet Charges.
- Sélectionner / Isoler depuis l'arbre ignorent les systèmes et cas décochés.
- Cases à cocher plus compactes (16 px) dans toute l'application.
- Correction : les boutons de l'onglet Résultats sont grisés tant que le modèle n'est pas calculé.
- Calcul EF : erreurs et avertissements du moteur affichés un par ligne dans le journal ; la réussite est lue dans le statut d'analyse, une erreur non bloquante ne fait plus échouer un calcul abouti.

### EN
- Side panel tabs in classic Windows style: square, slightly rounded corners, raised active tab, reduced height.
- Systems tab: classic tree branches (dotted lines, +/- boxes) and a checkbox per system to hide its elements in the 3D view.
- Systems tab: new Loads branch (families then load cases, as in Advance Design) with checkboxes to show or hide loads per case, count tooltips (point, linear, planar loads, imposed displacements) and Select / Isolate from the context menu. Replaces the "Load case" list of the Loads tab.
- Select / Isolate from the tree ignore unchecked systems and cases.
- More compact checkboxes (16 px) throughout the application.
- Fix: Results tab buttons are disabled until the model is calculated.
- FE calculation: engine errors and warnings shown one per line in the log; success is read from the analysis status, so a non-blocking error no longer fails a completed calculation.

## 2.21

### FR
- Interface plus douce : couleurs du thème harmonisées avec l'application, espacements plus aérés, fin des majuscules sur les boutons et onglets, coins arrondis.
- Charges dessinées en lignes : affichage jusqu'à près de 100 fois plus rapide sur les gros modèles, pointes visibles sous tous les angles. L'épaisseur des charges se règle désormais en pixels (remise à 1.5 px).
- Nouvelle option "Échelle automatique" (onglet Charges, cochée par défaut) : la plus forte charge de chaque type mesure 10 % de la taille du modèle ; décochée, les échelles manuelles en mètres s'appliquent.
- Propriétés des charges affichées dans les unités et décimales de force et de moment choisies dans la boîte de dialogue Unités.
- Contrôle modèle : sections des paramètres de détection plus lisibles ; dans le rapport des anomalies, le bouton "Voir" est entièrement visible et ne coupe plus une partie des gros modèles (idem pour le zoom sur la sélection).

### EN
- Softer interface: theme colors matched to the application, roomier spacing, no more uppercase on buttons and tabs, rounded corners.
- Loads drawn as lines: display up to almost 100 times faster on large models, arrow tips visible from any angle. Load thickness is now set in pixels (reset to 1.5 px).
- New "Automatic scale" option (Loads tab, checked by default): the largest load of each type is 10% of the model size; unchecked, the manual scales in meters apply.
- Load properties shown in the force and moment units and decimals chosen in the Units dialog.
- Model check: more readable detection settings sections; in the anomaly report, the "View" button is fully visible and no longer clips part of large models (same for zoom to selection).

## 2.20

### FR
- Export IFC exécuté en tâche de fond : la fenêtre ne se fige plus sur un gros modèle.
- Fermeture de l'application pendant un calcul, un chargement ou un export : confirmation demandée, puis arrêt propre des tâches en cours.
- Contrôle modèle : recherche des paires de surfaciques (chevauchement, connexion) beaucoup plus rapide sur les gros modèles.
- Adresse de l'API invalide ou non résolue : message d'erreur clair au lieu d'une erreur technique.
- Vérification des mises à jour : numéros de version avec suffixe (ex. 1.70g) correctement lus.
- Ajout de `requirements.txt` (dépendances figées) et `requirements-dev.txt` (tests et compilation PyInstaller).
- Contrôle modèle : plus de message dans la barre d'état (le résultat reste dans le journal) ; la barre d'état n'est plus affichée.
- Vérification de la licence Advance Design au lancement de l'API ("Licence détectée") et à l'ouverture d'un modèle ; message d'erreur dans le journal en cas de problème.
- Correction : le bouton "Calcul EF" ne disparaît plus après le chargement d'un modèle.

### EN
- IFC export now runs in the background: the window no longer freezes on large models.
- Closing the application during a calculation, loading or export: confirmation is requested, then running tasks are stopped.
- Model check: surface pair search (overlap, connection) much faster on large models.
- Invalid or unresolvable API address: clear error message instead of a technical error.
- Update check: version numbers with a suffix (e.g. 1.70g) are now read correctly.
- Added `requirements.txt` (pinned dependencies) and `requirements-dev.txt` (tests and PyInstaller build).
- Model check: no more status bar message (the result stays in the log); the status bar is no longer displayed.
- English wording harmonized: "Planar" instead of "Surface" for planar elements and supports.
- Advance Design licence check when the API is started ("Licence detected") and when opening a model; error message in the log if there is a problem.
- Fix: the "FE calculation" button no longer disappears after a model is loaded.

## 2.19

### FR
- Contrôle des appuis surfaciques (tous types : rigide, élastique, butée, avancé), entre eux : chevauchement (avertissement), connexion manquante (erreur) et sommets quasi alignés (avertissement).
- Contrôle des parois, entre elles : chevauchement (avertissement), connexion manquante (erreur) et sommets quasi alignés (avertissement).
- Contrôle des appuis linéaires, entre eux : chevauchement (avertissement), connexion manquante (erreur), quasi colinéaires (avertissement) et appuis superposés de même type (avertissement).
- Export du rapport : format Markdown par défaut, nouvel export HTML du tableau ; ordre des formats : .md, .html, .csv.
- Rapport des anomalies : nouveau filtre « Type d'élément » (filaire, surfacique, appui ponctuel, appui linéaire, appui surfacique, paroi).

### EN
- Planar support checks (all types: rigid, elastic, compression/tension only, advanced), between supports: overlap (warning), missing connection (error) and nearly collinear vertices (warning).
- Load area (wall) checks, between load areas: overlap (warning), missing connection (error) and nearly collinear vertices (warning).
- Linear support checks, between supports: overlap (warning), missing connection (error), nearly collinear (warning) and superposed supports of the same type (warning).
- Report export: Markdown is now the default format, new HTML export of the table; format order: .md, .html, .csv.
- Anomaly report: new "Element type" filter (linear, surface, punctual support, linear support, surface support, load area).

## 2.18

### FR
- Nouveau menu **Contrôle modèle** : détection des anomalies du modèle avant calcul, sans jamais le modifier. Sept familles : connexions manquantes, éléments dupliqués, chevauchements, éléments quasi colinéaires ou trop courts, surfaces dégénérées (aire, sommets confondus, auto-intersection, arêtes courtes), appuis manquants ou superposés. Gravité par type (erreur, avertissement, information).
- Rapport des anomalies filtrable par gravité et par type, avec un bouton « Voir » qui sélectionne et cadre l'anomalie, et export CSV ou Markdown (dossier et nom proposés d'après le fichier .fto).
- Symboles 3D semi-transparents (couleur selon la gravité, forme selon le type), sélection d'une anomalie depuis le rapport ou la vue 3D (Tab), fiche de l'anomalie dans le panneau Propriétés.
- Paramètres de détection (menu Contrôle modèle) : seuils réglables mémorisés dans la configuration, champs selon Unité et précision (notation scientifique sous la précision). Nouvelle grandeur « Tolérances » dans Paramètres > Unité et précision (mm et 2 décimales par défaut), utilisée pour les mesures et seuils du rapport.
- Deux extrémités à moins de 0,1 mm sont considérées comme le même nœud ; des éléments parfaitement alignés ne sont pas signalés comme quasi colinéaires.
- Les tests de widgets ne sont plus sautés (`test_qt_translation` crée une `QApplication`).
- Contrôle des surfaciques entre eux : chevauchement de deux surfaciques coplanaires (erreur), connexion manquante entre sommets de surfaciques différents (erreur, seuil de tolérance de connexion) et sommets quasi alignés dans un contour (avertissement). Les deux premiers peuvent être signalés ensemble pour un même couple.
- Paramètres de détection : nouvelle option « Taille maximale des symboles » (100 mm par défaut) qui plafonne les symboles sphériques ; la taille minimale reste prioritaire.
- Rapport des anomalies : la colonne « Éléments » affiche le numéro de l'élément (et non son identifiant interne) et passe à la ligne, sans ascenseur horizontal ni bouton « Voir » rogné.

### EN
- New **Model check** menu: detects model anomalies before analysis, never modifying the model. Seven families: missing connections, duplicate elements, overlaps, nearly collinear or too short elements, degenerate surfaces (area, coincident vertices, self-intersection, short edges), missing or overlapping supports. Severity per type (error, warning, information).
- Anomaly report filterable by severity and type, with a "View" button that selects and frames the anomaly, and CSV or Markdown export (folder and name suggested from the .fto file).
- Semi-transparent 3D symbols (color by severity, shape by type), anomaly selection from the report or the 3D view (Tab), anomaly sheet in the Properties panel.
- Detection settings (Model check menu): adjustable thresholds saved in the configuration, fields following Units and precision (scientific notation below the precision). New "Tolerances" quantity in Settings > Units and precision (mm and 2 decimals by default), used for the report measures and thresholds.
- Two ends closer than 0.1 mm are treated as the same node; perfectly aligned elements are not reported as nearly collinear.
- Widget tests are no longer skipped (`test_qt_translation` creates a `QApplication`).
- Surface-to-surface checks: overlap of two coplanar surfaces (error), missing connection between vertices of different surfaces (error, connection tolerance threshold) and nearly collinear vertices in an outline (warning). The first two can be reported together for the same pair.
- Detection settings: new "Maximum symbol size" option (100 mm by default) capping spherical symbols; the minimum size still takes precedence.
- Anomaly report: the "Elements" column shows the element number (not its internal identifier) and wraps, with no horizontal scrollbar and no clipped "View" button.

## 2.17

### FR
- Vue 3D : le clic droit ouvre un menu contextuel, différent sans sélection (vues, boîte de coupe, mode Navigation, sélection/zoom par fenêtre, export PNG) et avec sélection (isoler, inverser, effacer, zoomer sur la sélection, boîte de coupe sur la sélection). Il ne modifie jamais la sélection.
- Menu contextuel sans sélection : entrée « Annuler l'isolation » quand une isolation est active.
- Aide : raccourci **F1** pour ouvrir « Contrôles et raccourcis » ; la fenêtre est plus haute (plus de barre de défilement).
- Cycle de sélection : la touche **Tabulation** remplace le clic droit pour passer à l'élément suivant sous le curseur (**Ctrl+Tabulation** : ajouter à la sélection). Aide mise à jour.
- Onglet Statut : affichage de la version de l'API (« Version de l'API »), au-dessus de « État global ». Elle est aussi indiquée dans le journal au chargement, juste après « API accessible ».
- Correction : boîte de coupe, les traces de coupe disparaissaient quand elles étaient plus longues que la boîte (ex. dalle coupée sur plusieurs côtés) ; elles sont maintenant rognées correctement à la boîte.

### EN
- 3D view: right click opens a context menu, different without a selection (views, clip box, Navigation mode, window select/zoom, PNG export) and with a selection (isolate, invert, clear, zoom to selection, clip box on selection). It never changes the selection.
- Context menu without a selection: "Cancel isolation" entry when an isolation is active.
- Help: **F1** shortcut opens "Controls and shortcuts"; the window is taller (no more scrollbar).
- Selection cycling: the **Tab** key replaces right click to cycle to the next element under the cursor (**Ctrl+Tab**: add to selection). Help updated.
- Status tab: the API version ("API version") is now shown above "Overall state". It is also written to the log when loading, right after "API accessible".
- Fix: clip box, cut traces vanished when they were longer than the box (e.g. a slab cut on several sides); they are now clipped to the box correctly.

## 2.16

### FR
- Correction : l'export PNG avec un préréglage de résolution (HD, Full HD, QHD, 4K) n'incluait pas la minicarte ; elle est maintenant dessinée, à la même taille relative qu'à l'écran.
- Correction : en français, les boutons standards des boîtes de dialogue (Oui, Non, Annuler, Fermer…) restaient en anglais ; le catalogue de traduction Qt `qtbase` est désormais chargé.
- Correction : en modes « Profilés + … », l'extrémité des profils concaves (I, H, L, T, U…) s'affichait déformée (triangles parasites sur l'âme). Les faces d'extrémité concaves sont maintenant correctement découpées ; le temps de construction des profils est inchangé.
- Boîte de coupe : l'épaisseur des arêtes de coupe est réglable dans « Styles et épaisseurs » (1,5 par défaut), et conservée dans config.ini.
- Diagrammes de résultats : les étiquettes des valeurs min/max se placent désormais à l'extérieur du diagramme (et non plus dessus pour les valeurs du bas ou du côté), et restent bien placées quand on tourne la vue.
- Nouvelle fonction **Inverser la sélection** (bouton à la place de « Enregistrer la vue en PNG », qui passe à droite de « Afficher la boîte ») : l'élément sélectionné est désélectionné et tous les autres éléments sélectionnables (visibles, hors partie coupée par la boîte de coupe) deviennent sélectionnés. Sans sélection, le bouton ne fait rien.
- Boîte de coupe : l'affichage du cadre n'est plus conservé dans config.ini (le cadre est toujours affiché au lancement).
- Boutons à bascule de la carte Actions (boîte de coupe, afficher la boîte, minicarte, sélection par fenêtre, zoom fenêtre, mode Navigation) : l'état actif est désormais visible (fond bleu). Même principe pour les boutons ON / OFF de l'API, dont l'état courant est affiché sur fond bleu.
- Mode « Profilés + Rendu plein » : les arêtes des éléments surfaciques sont désormais tracées en noir (contour des dalles et voiles, comme pour les filaires).
- Nouveau mode d'affichage **Filaire 3D** (en dernière position de la liste) : comme « Profilés + Rendu plein » mais avec les arêtes seules, sans faces et en transparence totale, en gris foncé uniforme. Les éléments restent sélectionnables au clic ; transparence et « Couleurs par section » sont grisées dans ce mode.

### EN
- Fix: PNG export with a resolution preset (HD, Full HD, QHD, 4K) did not include the minimap; it is now drawn, at the same relative size as on screen.
- Fix: in French, the standard dialog buttons (Yes, No, Cancel, Close…) stayed in English; the Qt `qtbase` translation catalog is now loaded.
- Fix: in "Profiles + …" modes, the end of concave profiles (I, H, L, T, U…) was drawn distorted (stray triangles on the web). Concave end faces are now triangulated correctly; profile build time is unchanged.
- Clip box: the cut-edge thickness can be set in "Styles and thicknesses" (1.5 by default) and is saved in config.ini.
- Result diagrams: the min/max value labels are now placed outside the diagram (instead of on top of it for the lower or side values) and stay well placed when the view is rotated.
- New **Invert selection** function (button in place of "Save view as PNG", which moves to the right of "Show box"): the selected element is deselected and every other selectable element (visible, outside the part cut by the clip box) becomes selected. With no selection, the button does nothing.
- Clip box: the frame visibility is no longer saved in config.ini (the frame is always shown at startup).
- Toggle buttons in the Actions card (clip box, show box, minimap, window selection, zoom window, Navigation mode): the active state is now visible (blue background). Same principle for the API ON / OFF buttons, whose current state is shown on a blue background.
- "Profiles + Full render" mode: the edges of planar elements are now drawn in black (outline of slabs and walls, as for linear elements).
- New **3D wireframe** display mode (last in the list): like "Profiles + Full render" but with edges only, no faces and fully see-through, in a uniform dark gray. Elements stay selectable by click; transparency and "Color by section" are greyed out in this mode.

## 2.15

### FR
- Minicarte : son état (affichée ou masquée) est désormais conservé dans `config.ini` et restauré au lancement.
- Nouvelle **boîte de coupe** (bouton sous les filtres, raccourci `Alt+C`) : isole une zone du modèle avec une boîte alignée sur les axes. Tout ce qui est hors de la boîte est masqué et non sélectionnable (clic et sélection par fenêtre jugés sur la partie visible). Six poignées de face et une poignée centrale permettent de la déplacer en temps réel ; la trace de la coupe est dessinée en rouge sur les profilés, les surfaciques et les appuis surfaciques (points pour les filaires). Charges, diagrammes, maillage EF et surbrillances sont coupés comme le reste. La minicarte n'est pas coupée ; l'export PNG reproduit la coupe sans le cadre ni les poignées.
- Boîte de coupe : bouton « Afficher la boîte » (masque le cadre et les poignées en gardant la coupe), marge d'ajustement réglable (Paramètres > Vue 3D > Boîte de coupe), couleurs de la boîte et des arêtes de coupe dans « Styles et épaisseurs », conservées dans config.ini avec la marge et l'affichage du cadre. Zoom étendu et vues standard cadrent sur la boîte quand la coupe est active.
- Minicarte : l'emprise de la boîte de coupe y est affichée (rectangle de la couleur de la boîte) tant que la coupe est active.

### EN
- Minimap: its state (shown or hidden) is now saved in `config.ini` and restored at startup.
- New **clip box** (button under the filters, `Alt+C` shortcut): isolates an area of the model with an axis-aligned box. Everything outside the box is hidden and not selectable (click and window selection are judged on the visible part). Six face handles and a center handle move it in real time; the cut trace is drawn in red on profiles, planar elements and planar supports (points for linear elements). Loads, result diagrams, FE mesh and selection highlights are clipped like the rest. The minimap is not clipped; PNG export reproduces the cut without the frame or handles.
- Clip box: "Show box" button (hides the frame and handles while keeping the cut), adjustable fit margin (Settings > 3D view > Clip box), box and cut-edge colors in "Styles and thicknesses", saved in config.ini along with the margin and the frame visibility. Zoom to fit and the standard views frame the box while the cut is active.
- Minimap: the clip box footprint is shown (rectangle in the box color) while the cut is active.

## 2.14

### FR
- Minicarte : la taille du modèle dans son viewport ne change plus quand la caméra principale bouge ou s'éloigne (cadrage figé sur le modèle, avec une marge sur tous les côtés). Quand la caméra sort de la zone affichée, le cercle et le cône sont remplacés par une flèche collée au bord (hors du modèle), indiquant la position et la direction de visée ; ils reviennent dès que la caméra rentre dans la zone.
- Nouveau menu « Aide » (en dernier, après « Paramètres ») : « Contrôles et raccourcis », « Vérifier les mises à jour » et « À propos » (ces deux derniers déplacés depuis le menu Fichier).
- Nouvelle boîte de dialogue « Contrôles et raccourcis » listant tous les raccourcis clavier et souris, avec une section dédiée au mode Navigation. Elle remplace le libellé « Contrôles 🛈 » du panneau de gauche, supprimé.
- Éclairage de la scène : les sliders d'azimut et d'élévation avancent par pas de 0,5° (au lieu de 1°) ; alignement des sliders et taille uniforme des champs numériques.

### EN
- Minimap: the model's size in its viewport no longer changes when the main camera moves or zooms out (framing locked on the model, with a margin on all sides). When the camera leaves the displayed area, the circle and cone are replaced by an arrow at the edge (outside the model) showing position and look direction; they return as soon as the camera is back inside.
- New "Help" menu (last, after "Settings"): "Controls and shortcuts", "Check for updates" and "About" (the latter two moved from the File menu).
- New "Controls and shortcuts" dialog listing all keyboard and mouse shortcuts, with a dedicated Navigation mode section. It replaces the "Controls 🛈" label in the left panel, which is removed.
- Scene lighting: azimuth and elevation sliders now step by 0.5° (instead of 1°); sliders are aligned and numeric fields share a uniform size.

## 2.13

### FR
- Correction : en projection orthogonale, le cône d'orientation de la minicarte pouvait apparaître comme un simple triangle rectangle au lieu d'un éventail de direction — coïncidence entre l'angle fixe (45°) et la direction à 45° de la vue isométrique par défaut. Angle réduit à 25°.
- Modes d'affichage « Profilés + … » : nouvelle case « Épaisseur des surfaciques » (sous « Couleurs par section »), cochée par défaut, grisée hors des modes Profilés. Affiche les dalles/voiles sous forme de solide épaissi (épaisseur du panneau, décalé de son excentrement le long de la normale locale) au lieu d'une face plane sans épaisseur.
- Correction : avec l'épaisseur des surfaciques activée, sélectionner un élément surfacique en mode « Profilés + Rendu plein » ne changeait pas sa couleur (surbrillance de sélection enterrée à l'intérieur du solide opaque, car construite sans l'épaisseur).
- Correction : la surbrillance de sélection des surfaciques n'apparaissait pas de façon fiable sur les éléments quasi perpendiculaires à la caméra (ex : une toiture vue de dessus), à cause d'un scintillement de profondeur (z-fighting) avec la face de base coïncidente.
- Vérification de mise à jour au démarrage : un message est désormais ajouté au journal lorsque la vérification indique que la version installée est déjà la dernière disponible.
- Onglet Systèmes : clic droit sur une branche de l'arborescence → nouvelles entrées « Déplier tout » / « Replier tout », appliquées uniquement à la ou aux branches sélectionnées.
- Réorganisation des onglets du panneau latéral : 1ère ligne Journal / Propriétés / Résultats / Charges / Métré, 2ème ligne Statut / Systèmes.

### EN
- Fix: in orthogonal projection, the minimap's orientation cone could look like a plain right triangle instead of a direction fan — coincidence between the fixed angle (45°) and the 45° direction of the default isometric view. Angle reduced to 25°.
- "Profiles + …" display modes: new "Planar elements thickness" checkbox (under "Color by section"), checked by default, greyed out outside Profiles modes. Renders slabs/walls as a thickened solid (panel thickness, offset by its eccentricity along the local normal) instead of a flat, thickness-less face.
- Fix: with planar thickness enabled, selecting a planar element in "Profiles + Full render" mode did not change its color (selection highlight buried inside the opaque solid, built without the thickness).
- Fix: the planar selection highlight did not reliably appear on elements nearly perpendicular to the camera (e.g. a roof viewed from above), due to z-fighting with the coincident base face.
- Startup update check: a log message is now added when the check finds that the installed version is already the latest available.
- Systems tab: right-clicking a tree branch now offers "Expand all" / "Collapse all" entries, applied only to the selected branch(es).
- Reordered the side panel tabs: 1st row Log / Properties / Results / Loads / Takeoff, 2nd row Status / Systems.

## 2.12

### FR
- Mode Navigation : augmentation de la vitesse de déplacement par défaut.
- Nouvelle **Minicarte** : vue orthographique 2D en incrustation (bas-gauche par défaut) montrant le modèle complet en filaire simplifié vu de dessus, avec un indicateur de position/orientation de la caméra principale (cercle + cône, couleur `#cee0f5`, contour orange vif pour rester visible sur des modèles filaires denses). Les éléments surfaciques (et appuis surfaciques) apparaissent avec des faces pleines semi-transparentes en plus des arêtes, pour rester bien visibles. Le trièdre d'axes passe automatiquement dans le coin opposé lorsque la minicarte occupe le coin bas-gauche, pour éviter le chevauchement. Bouton dédié entre « Sélection par fenêtre » et « Lancer le calcul (EF) », menu « Paramètres > Minicarte » pour choisir le coin (bas-gauche/bas-droite) et la taille (grande 300×300 px par défaut / petite 200×200 px), ces deux préférences étant conservées dans `config.ini`. Désactivée par défaut au lancement (son état affiché/masqué n'est lui pas conservé). Reste disponible en mode Navigation.

### EN
- Navigation mode: increased default movement speed.
- New **Minimap**: 2D orthographic picture-in-picture view (bottom-left by default) showing the full model in simplified top-down wireframe, with a position/orientation indicator for the main camera (circle + cone, color `#cee0f5`, bright orange outline to stay visible on dense wireframe models). Planar elements (and planar supports) render with semi-transparent filled faces in addition to their edges, so they stay clearly visible. The corner axes triad automatically moves to the opposite corner when the minimap occupies the bottom-left corner, avoiding overlap. Dedicated button between "Window selection" and "Run FE calculation", "Settings > Minimap" menu to choose the corner (bottom-left/bottom-right) and the size (large 300×300 px by default / small 200×200 px), both preferences saved to `config.ini`. Off by default on launch (its shown/hidden state itself is not persisted). Available during Navigation mode.

## 2.11

### FR
- Nouveau mode **Navigation** (caméra libre) : bouton dédié juste après « Vue isométrique ». Déplacement au clavier (ZQSD en français, WASD en anglais, selon la langue de l'application), regard à la souris (clic droit maintenu), accélération (Maj) et ralenti (Ctrl), retour à la vue étendue (Home), sortie sans effacer la sélection (Échap). La sélection d'éléments au clic gauche reste disponible pendant le mode. Avancer/reculer suit la direction de visée complète (pour plonger/remonter en regardant vers le bas ou le haut) ; se déplacer à gauche/droite et monter/descendre restent horizontaux/verticaux purs. Repère d'éclairage visible pendant le dialogue Éclairage : ligne origine → position de la lumière.
- Correction : un clic gauche sur une zone vide en mode Navigation provoquait un plantage du viewer (aucun message d'erreur).
- Correction : certains éléments filaires en mode « Profilés + rendu plein » s'affichaient mal éclairés ou noirs (défaut dans le calcul des normales des solides de profilés, indépendant du mode Navigation mais plus visible du fait de la possibilité de s'en approcher de très près). Amélioration significative, non garantie parfaite sur tous les cas.
- Correction : l'activation du mode Navigation provoquait un zoom arrière involontaire (le champ de vision était forcé à 65°). Le champ de vision n'est plus modifié par le mode.
- Réorganisation interne (sans changement de comportement) : le code de l'éclairage de la scène et du mode Navigation est isolé dans deux nouveaux fichiers (`scene_light.py`, `flight_navigation.py`) plutôt que dans `viewer_widget.py`.
- Changement de comportement : en quittant le mode Navigation (Échap ou bouton), la caméra reste à la position/orientation atteinte, au lieu de revenir à la vue précédant l'activation.

### EN
- New **Navigation** mode (free-flight camera): dedicated button right after "Isometric view". Keyboard movement (ZQSD in French, WASD in English, depending on the application language), mouse look (hold right-click), speed boost (Shift) and slow-down (Ctrl), reset view (Home), exit without clearing the selection (Escape). Left-click element selection still works during the mode. Forward/backward follows the full look direction (to dive/climb while looking down or up); strafing left/right and moving up/down stay purely horizontal/vertical. Lighting gizmo visible during the Lighting dialog: origin → light position line.
- Fix: left-clicking empty space while in Navigation mode crashed the viewer (no error message).
- Fix: some linear elements in "Profiles + full render" mode appeared poorly lit or black (defect in the profile solid normal computation, unrelated to Navigation mode but more noticeable since it now allows getting very close). Significant improvement, not guaranteed perfect in every case.
- Fix: activating Navigation mode caused an unintended zoom-out (the field of view was forced to 65°). The field of view is no longer changed by the mode.
- Internal reorganization (no behavior change): scene lighting and Navigation mode code moved out of `viewer_widget.py` into two new files (`scene_light.py`, `flight_navigation.py`).
- Behavior change: exiting Navigation mode (Escape or button) now keeps the camera at the position/orientation reached, instead of returning to the view from before activation.

## 2.10

### FR
- Nouveau menu « Paramètres > Vue 3D > Éclairage... » : réglage de l'intensité, de l'azimut et de l'élévation de la lumière de la scène 3D, avec application en direct et retour aux valeurs par défaut.
- Bouton « Lancer le calcul (EF) » : lorsqu'il est grisé (modèle déjà calculé et maillé), Ctrl+clic force le lancement d'un nouveau calcul, avec la même boîte de confirmation habituelle.
- Correction : l'affichage des résultats de déplacements sur les éléments filaires ne fonctionnait plus (l'élément recherché dans la réponse de l'API n'était pas correctement identifié). Les efforts et contraintes n'étaient pas affectés.

### EN
- New "Settings > 3D View > Lighting..." menu: adjust intensity, azimuth and elevation of the 3D scene light, with live preview and reset to defaults.
- "Run FE calculation" button: when greyed out (model already calculated and meshed), Ctrl+click forces a new calculation, with the same usual confirmation dialog.
- Fix: displacement results on linear elements were no longer displayed (the element was not correctly identified in the API response). Forces and stresses were not affected.

## 2.09

### FR
- Nouvel onglet « Statut » (après « Systèmes ») : affiche l'état du modèle lu via l'API (GetAnalysisModelStatus) : état global, modèle analytique et état du maillage, calcul éléments finis (effectué ou non, nombre de cas calculés), expertise (Béton / Métal / Bois / Mixte) et présence de phases de construction, sous forme de cases à cocher.
- La présence de résultats de calcul est désormais déterminée à partir du statut du modèle (plus rapide, sans sonde de lecture de résultats). La sonde est conservée en secours si le statut est indisponible, et juste après un calcul EF pour confirmer que les résultats sont lisibles.
- Le bouton « Lancer le calcul (EF) » quitte l'onglet « Résultats » pour le panneau Actions, à droite de « Sélection par fenêtre ». Il est grisé, avec l'infobulle « Calculs non-nécessaires, résultats déjà disponibles », lorsque le modèle est déjà calculé et maillé.
- Panneau Actions : le bouton « Sélection par fenêtre » est déplacé sur la ligne des boutons de zoom, à droite de « Zoom fenêtre ».
- Onglet « Propriétés » : les cases à cocher (relaxations, appuis, etc.) sont de vraies cases en lecture seule, identiques à celles de l'onglet « Statut ».

### EN
- New "Status" tab (after "Systems"): shows the model state read through the API (GetAnalysisModelStatus): overall state, analysis model and mesh state, finite element analysis (done or not, number of calculated cases), expertise (Concrete / Steel / Timber / Composite) and presence of construction stages, using checkboxes.
- The presence of analysis results is now determined from the model status (faster, no results-reading probe). The probe is kept as a fallback when the status is unavailable, and right after an FE calculation to confirm results are readable.
- The "Run FE calculation" button moves from the "Results" tab to the Actions panel, to the right of "Window selection". It is greyed out, with the tooltip "Calculation not needed, results already available", when the model is already calculated and meshed.
- Actions panel: the "Window selection" button moves to the zoom buttons row, to the right of "Zoom window".
- "Properties" tab: checkboxes (releases, supports, etc.) are now real read-only checkboxes, identical to those of the "Status" tab.

## 2.08

### FR
- Onglet « Systèmes » : chaque système/sous-système affiche désormais une infobulle listant le nombre d'éléments contenus dans la branche (système + sous-systèmes), une ligne par type non nul : filaire, surfacique, appui ponctuel, appui linéaire, appui surfacique, paroi (élément de type « load area »).
- Onglet « Systèmes » : le système racine est développé automatiquement au chargement du modèle.
- Onglets (toutes les lignes) : les onglets non actifs ont maintenant un contour visible, comme dans les autres logiciels, y compris en thème clair où ils se distinguaient mal du fond.

### EN
- "Systems" tab: each system/sub-system now shows a tooltip listing the number of elements contained in the branch (system + sub-systems), one line per non-zero type: linear, planar, punctual support, linear support, planar support, wall (load area element).
- "Systems" tab: the root system is now automatically expanded when the model loads.
- Tabs (all rows): inactive tabs now have a visible outline, like in other software, including in the light theme where they used to blend into the background.

## 2.07

### FR
- Nouvel onglet « Systèmes » (sur une deuxième ligne d'onglets, sous « Journal ») : affiche l'arborescence des systèmes structuraux du modèle (systèmes et sous-systèmes uniquement), avec développement/réduction par système. La hauteur (h = ...) est affichée pour les systèmes de type niveau. Clic droit sur un ou plusieurs systèmes sélectionnés : « Sélectionner » ou « Isoler » applique l'action à tous les éléments du ou des systèmes et de leurs sous-systèmes ; le journal affiche le même récapitulatif que pour une sélection par fenêtre.
- Correction : en modes « Profilés + ... », annuler une isolation (ou modifier les filtres structuraux) ne reconstruisait pas le solide des profils via la barre de progression, contrairement à l'entrée dans ce mode d'affichage — sur un gros modèle, l'interface pouvait sembler figée pendant cette reconstruction. La reconstruction passe désormais systématiquement par la barre de progression en arrière-plan.

### EN
- New "Systems" tab (on a second row of tabs, below "Journal"): displays the model's structural system tree (systems and sub-systems only), with per-system expand/collapse. Height (h = ...) is shown for level-type systems. Right-click on one or more selected systems: "Select" or "Isolate" applies the action to all elements of the system(s) and their sub-systems; the journal shows the same summary as a window selection.
- Fix: in "Profiles + ..." display modes, cancelling an isolation (or changing structural filters) did not rebuild the profile solid through the progress bar, unlike entering that display mode — on a large model, the UI could appear frozen during that rebuild. The rebuild now always goes through the background progress bar.

## 2.06

### FR
- Vérification des mises à jour : au démarrage, une notification silencieuse signale si une nouvelle version est disponible sur le dépôt GitHub (lien vers la release). Nouvelle entrée « Vérifier les mises à jour » dans le menu Fichier pour lancer la vérification manuellement (indique aussi si la version est déjà à jour, ou si la vérification a échoué faute d'accès réseau).

### EN
- Update check: on startup, a silent notification signals if a newer version is available on the GitHub repository (link to the release). New "Check for updates" entry in the File menu to trigger the check manually (also reports if the version is already up to date, or if the check failed due to no network access).

## 2.05

### FR
- Nouvelle entrée « Fermer » dans le menu Fichier (après « Ouvrir ») : ferme le projet en cours côté API s'il est encore ouvert, décharge le fichier affiché dans le viewer et réinitialise l'interface (compteurs, filtres, résultats) à son état initial.
- Le logiciel est désormais disponible en anglais : nouveau sous-menu « Language » dans Paramètres (Français / English). Le changement de langue s'applique au redémarrage de l'application.

### EN
- New "Close" entry in the File menu (after "Open"): closes the current project on the API side if still open, unloads the currently displayed file in the viewer, and resets the interface (counts, filters, results) to its initial state.
- The software is now available in English: new "Language" submenu in Settings (Français / English). The language change takes effect on the next application restart.

## 2.04

### FR
- Export PNG (bouton caméra) : la boîte de dialogue permet désormais de choisir entre le multiplicateur existant (1 à 3) et des résolutions standard fixes (HD 1280×720, FHD 1920×1080, QHD 2560×1440, 4K UHD 3840×2160). Le choix (mode et valeur) est sauvegardé dans le fichier de configuration.
- Nouvelles icônes pour « Sélection par fenêtre » et « Zoom étendu ».
- Modes « Profilés + Faces cachées » et « Profilés + Rendu plein » : une barre de progression s'affiche désormais pendant la construction des solides (progression élément par élément, plus de gel de l'interface) ; le temps de construction a aussi été réduit pour les sections sans trou et les profils simples.
- Affichage des charges (ponctuelles/linéaires/surfaciques) : la barre de progression avance désormais élément par élément, comme pour les modes Profilés (au lieu de paliers fixes par étape).
- Affichage des charges : cocher/décocher un type de charge, changer son échelle ou son cas de charge ne reconstruit plus que ce qui a réellement changé, au lieu de systématiquement reconstruire tous les types actuellement affichés.
- Correction : après un changement de modèle, le type de charge « surfaciques » pouvait rester marqué comme affiché en interne (bien que la case soit décochée à l'écran), provoquant sa reconstruction inutile dès qu'un autre type de charge était affiché.

### EN
- PNG export (camera button): the dialog now lets you choose between the existing multiplier (1 to 3) and fixed standard resolutions (HD 1280×720, FHD 1920×1080, QHD 2560×1440, 4K UHD 3840×2160). The choice (mode and value) is now saved in the configuration file.
- New icons for "Window selection" and "Zoom to fit".
- "Profiles + Hidden faces" and "Profiles + Full render" modes: a progress bar is now shown while building the solids (progress per processed element, no more UI freeze); build time was also reduced for hole-free sections and simple profiles.
- Load display (point/linear/planar): the progress bar now advances element by element, like the Profiles modes (instead of fixed per-stage steps).
- Load display: toggling a load type, changing its scale, or changing its load case no longer rebuilds every currently displayed load type, only what actually changed.
- Fix: after switching models, the "planar" load type could stay internally marked as shown (even though its checkbox was unchecked), causing it to be needlessly rebuilt as soon as another load type was displayed.

## 2.03

### FR
- Le bouton « Démarrer/Arrêter API » est remplacé par trois icônes : On, Off et Redémarrer (infobulles dédiées). L'icône On ou Off est atténuée selon l'état de l'API ; Redémarrer n'est actif que si l'API tourne.
- Le bouton « Charger le modèle » devient une icône, placée sur la même ligne que le champ chemin et le bouton Parcourir. Il est désactivé tant que l'API n'est pas démarrée ou que le chemin est vide.
- Carte « Projet » réorganisée : ligne 1 = contrôles API, ligne 2 = chemin + Parcourir + Charger.

### EN
- The "Start/Stop API" button is replaced by three icons: On, Off and Restart (with dedicated tooltips). The On or Off icon is dimmed depending on the API state; Restart is enabled only while the API is running.
- The "Load model" button becomes an icon, on the same row as the path field and the Browse button. It is disabled while the API is not running or the path is empty.
- "Project" card reorganised: row 1 = API controls, row 2 = path + Browse + Load.

## 2.02

### FR
- Nouvelle fonction « Sélection par fenêtre » : icône dédiée et raccourci via Alt+S.
- Fenêtre tracée de gauche à droite : seules les entités entièrement comprises dans le rectangle sont sélectionnées. Tracée de droite à gauche : entités comprises et entités intersectées par le rectangle. Ctrl ajoute à la sélection courante. Clic droit ou Échap annule.
- Le journal affiche un récapitulatif après une sélection par fenêtre et après « Isoler » (nombre d'éléments par type : filaires, surfaciques, parois, appuis, charges).
- Nouvelle fonction « Zoom fenêtre » : icône dédiée (à côté de « Zoom étendu ») et raccourci Alt+W. Deux clics définissent un rectangle (comme la sélection par fenêtre) sur lequel la caméra se recadre. Clic droit ou Échap annule.
- Pendant le chargement d'un modèle, toutes les icônes de la section « Actions » sont maintenant grisées et désactivées ; les modes actifs (sélection par fenêtre, zoom fenêtre, isolation) sont annulés au démarrage du chargement.

### EN
- New "Window selection" tool: dedicated icon and Alt+S shortcut.
- Window drawn left to right: only entities fully enclosed in the rectangle are selected. Drawn right to left: enclosed entities plus entities crossed by the rectangle. Ctrl adds to the current selection. Right-click or Esc cancels.
- The log shows a summary after a window selection and after "Isolate" (element count per type: linear, planar, walls, supports, loads).
- New "Window zoom" tool: dedicated icon (next to "Zoom to fit") and Alt+W shortcut. Two clicks define a rectangle (like the window selection) the camera zooms to. Right-click or Esc cancels.
- While a model is loading, all icons in the "Actions" section are now greyed out and disabled; active modes (window selection, window zoom, isolation) are cancelled when loading starts.

## 2.01

### FR
- Poutres à section variable : l'onglet Propriétés affiche désormais deux lignes « Section début » et « Section fin » au lieu d'une seule.
- Nouveau curseur « Transparence profilés » (défaut 65 %), actif uniquement en mode « Profilés + Faces cachées » ; le curseur de transparence des surfaces n'agit plus sur les solides des filaires.
- Chargement d'un modèle : le retour au mode d'affichage par défaut (« Filaire + Faces cachées ») se fait maintenant avant le rendu du nouveau modèle, ce qui évite un premier rendu intermédiaire en mode Profilés (lent sur les gros modèles).
- Correction : `sectionOrientationAngle` (renvoyé en radians par l'API) était converti une seconde fois lors de la construction du repère local — le repère des diagrammes de résultats n'était quasiment pas tourné pour les barres à section orientée. Les diagrammes s'orientent maintenant dans le bon plan.
- Correction : après une multi-sélection de filaires et l'affichage d'un diagramme, une sélection unique ultérieure rechargeait les résultats de l'ancienne multi-sélection ; il est de nouveau possible d'obtenir les résultats d'un seul élément.

### EN
- Variable-section beams: the Properties tab now shows two rows, "Start section" and "End section", instead of a single one.
- New "Profiles transparency" slider (default 65%), active only in "Profiles + Hidden faces" mode; the surfaces transparency slider no longer affects the linear-element solids.
- Model load: the reset to the default render mode ("Wireframe + Hidden faces") now happens before the new model is rendered, avoiding an intermediate render in Profiles mode (slow on large models).
- Fix: `sectionOrientationAngle` (returned in radians by the API) was converted a second time when building the local frame — the results-diagram frame was barely rotated for beams with an oriented section. Diagrams now orient in the correct plane.
- Fix: after a multi-selection of linear elements and showing a diagram, a later single selection reloaded the results of the previous multi-selection; single-element results are available again.

## 2.00

### FR
- Vue graphique : deux nouveaux modes de visualisation, « Profilés + Faces cachées » et « Profilés + Rendu plein ». Les éléments filaires y sont dessinés avec leur section 3D réelle (solide extrudé) au lieu d'un simple trait.
- Sections gérées : I/H, U, L/cornière, T, T dissymétrique, rectangulaire et circulaire (pleines et tubes creux), Z, Oméga, Sigma ; profilés composés CS1 à CS7 ; poutres à section variable (interpolation section début → section fin) ; jarrets (goussets) début et/ou fin, en haut, en bas ou haut et bas.
- L'angle d'orientation de la section et l'excentrement sont pris en compte ; la géométrie affichée est identique à celle de l'export IFC.
- « Profilés + Rendu plein » : solide ombré avec arêtes visibles. « Profilés + Faces cachées » : solide lissé.
- La sélection colore directement le(s) solide(s) de l'élément sélectionné dans la couleur de sélection (échange de scalaires, sans reconstruction).
- Au chargement d'un modèle, le mode de visualisation revient au défaut « Filaire + Faces cachées ».
- Interne : toute la géométrie de section pure est extraite du module d'export IFC vers un module partagé (`section_geometry.py`), sans changement de comportement de l'export IFC.

### EN
- Graphic view: two new render modes, "Profiles + Hidden faces" and "Profiles + Full render". Linear elements are drawn with their real 3D cross-section (extruded solid) instead of a plain line.
- Supported sections: I/H, U, L/angle, T, unequal T, rectangular and circular (solid and hollow tubes), Z, Omega, Sigma; combined sections CS1 to CS7; variable-section beams (loft from start to end section); haunches at start and/or end, top, bottom or top-and-bottom.
- Section orientation angle and eccentricity are honoured; the displayed geometry matches the IFC export.
- "Profiles + Full render": shaded solid with visible edges. "Profiles + Hidden faces": smooth solid.
- Selection recolors the selected element's solid(s) directly in the selection color (scalar swap, no rebuild).
- On model load the render mode returns to the default "Wireframe + Hidden faces".
- Internal: all pure section geometry is moved from the IFC export module into a shared module (`section_geometry.py`), with no change to the IFC export behavior.

## 1.96

### FR
- Nouveau menu Paramètres > Unités et précision : choix de l'unité et du nombre de décimales par grandeur (longueurs éléments, longueurs sections, efforts, moments, contraintes, angles, aires). Réglages sauvés dans config.ini et appliqués aux onglets Propriétés et Résultats, aux diagrammes 3D, à l'overlay de coordonnées et à l'export .xlsx. À la validation, les onglets Propriétés et Mètre sont rafraîchis en mémoire, sans rechargement du modèle.
- L'affichage automatique cm/mm des épaisseurs est remplacé par l'unité fixe choisie (défaut cm). Angles et aires passent d'un affichage à 6 chiffres significatifs à un nombre de décimales fixe (défaut 2).
- Les très petites valeurs d'efforts/moments/longueurs s'affichent désormais en notation scientifique au lieu d'un arrondi à 0.

### EN
- New Settings > Units and precision menu: pick the unit and the number of decimals per quantity (element lengths, section lengths, forces, moments, stresses, angles, areas). Saved to config.ini and applied to the Properties and Results tabs, 3D diagrams, the coordinate overlay and the .xlsx export. On confirmation the Properties and Metre tabs refresh in memory, without reloading the model.
- The automatic cm/mm display of thicknesses is replaced by the fixed chosen unit (default cm). Angles and areas move from 6 significant figures to a fixed number of decimals (default 2).
- Very small force/moment/length values are now shown in scientific notation instead of being rounded to 0.

## 1.95

### FR
- Sélection : en modes Faces cachées et Filaire + faces cachées, le cycle de sélection (clic droit répété) atteint désormais les éléments situés derrière une face surfacique (ex. poteau derrière un voile). Modes Filaire et Rendu plein inchangés.

### EN
- Selection: in Hidden faces and Wireframe + hidden faces modes, the selection cycle (repeated right-click) now reaches elements located behind a surface face (e.g. a column behind a wall). Wireframe and Full render modes unchanged.

## 1.94

### FR
- Calcul éléments finis : nouvelle icône dans l'onglet Résultats qui lance le calcul via l'API (POST LaunchAnalysis). L'appel est bloquant ; un compteur de temps écoulé s'affiche dans la zone des barres de progression pendant l'attente.
- Le projet est ouvert automatiquement si nécessaire, ou la session déjà ouverte est réutilisée.
- Après un calcul réussi, le modèle est rechargé automatiquement : les résultats deviennent consultables (onglet Résultats actif, cas de charge peuplés) et le projet reste ouvert.
- Rechargement post-calcul : la détection des résultats est retentée pendant quelques secondes (le magasin de résultats d'Advance Design pouvant n'être interrogeable qu'avec un léger différé après LaunchAnalysis), ce qui évitait parfois un "Aucun résultat disponible" erroné.
- Paramètres > Calcul EF : délai maximum configurable (défaut 2 h, 0 = illimité). En cas de dépassement, le message indique d'augmenter le délai.
- Journal : message "Calcul élément fini en cours. Cette étape peut durer plusieurs minutes." au démarrage ; le cas où l'API répond HTTP 200 mais signale un échec (modèle non maillable, licence, etc.) est distingué du succès.
- Correction : la vue graphique ne démarrait plus avec certaines versions de VTK (AddActor2D absent du binding Python) ; remplacé par AddViewProp.

### EN
- Finite element analysis: new icon in the Results tab that launches the analysis through the API (POST LaunchAnalysis). The call is blocking; an elapsed-time counter is shown in the progress bar area while waiting.
- The project is opened automatically when needed, or the already-open session is reused.
- After a successful analysis the model is reloaded automatically: results become available (Results tab enabled, load cases populated) and the project stays open.
- Post-analysis reload: results detection is retried for a few seconds (Advance Design's result store may only become queryable with a slight delay after LaunchAnalysis), which sometimes caused a wrong "No results available".
- Settings > Calcul EF: configurable maximum timeout (default 2 h, 0 = unlimited). On timeout the message advises to raise the limit.
- Journal: "Finite element analysis running. This step may take several minutes." message at start; the case where the API returns HTTP 200 but reports a failure (non-meshable model, license, etc.) is distinguished from success.
- Fix: the graphic view failed to start with some VTK versions (AddActor2D missing from the Python binding); replaced with AddViewProp.

## 1.93

### FR
- Export résultats .xlsx : en sélection multiple de filaires, le classeur contient désormais un onglet par élément (auparavant seul le dernier élément était exporté).
- Export résultats .xlsx : ajout en tête de chaque onglet du numéro et du nom du cas de charge actif lors de l'export.
- Export IFC : sans sélection, le modèle complet est exporté ; avec une sélection d'éléments, seuls les éléments sélectionnés sont exportés.

### EN
- Results .xlsx export: with a multi-selection of linear elements, the workbook now contains one sheet per element (previously only the last element was exported).
- Results .xlsx export: each sheet now starts with the number and name of the load case active at export time.
- IFC export: with no selection the full model is exported; with an element selection only the selected elements are exported.

## 1.92

### FR
- Vue graphique : affichage dans le coin haut-gauche de la vue courante (Vue de face, de derrière, de gauche, de droite, de dessus, de dessous, isométrique, ou « Vue utilisateur ») et, en dessous, des coordonnées X, Y, Z de la position de la souris (deux décimales). Rien n'est affiché si aucun modèle n'est chargé.
- Boutons de vue : le premier clic affiche désormais la vue « de départ » (Vue de face, Vue de gauche, Vue de dessus) avant de basculer sur l'opposée.
- Nouvelle icône pour le bouton « Isoler ».
- Isolation : reclic sur « Isoler » avec une sélection différente → isole la nouvelle sélection ; avec une sélection identique ou vide → annule l'isolation.
- Correction : après isolation, les parois et les appuis redeviennent sélectionnables (mauvais index de picking sur les sous-ensembles isolés).

### EN
- Graphic view: top-left overlay showing the current view (Front, Back, Left, Right, Top, Bottom, Isometric, or "User view") and, below it, the X, Y, Z coordinates of the mouse position (two decimals). Nothing is shown when no model is loaded.
- View buttons: the first click now shows the "start" view (Front, Left, Top) before toggling to the opposite one.
- New icon for the "Isolate" button.
- Isolation: clicking "Isolate" again with a different selection now isolates the new selection; with an identical or empty selection it cancels isolation.
- Fix: after isolation, load areas and supports are selectable again (wrong picking index on isolated subsets).

## 1.91

### FR
- Bouton appareil photo : enregistre la vue graphique VTK en PNG (nommé d'après le fichier ouvert, indicé `_1`, `_2`, ... sans écrasement)
- Paramètres > Export PNG : échelle du rendu réglable (entier de 1 à 3, défaut 1)
- Correction : la vue graphique VTK suit désormais le thème sombre

### EN
- Camera button: saves the VTK graphic view as PNG (named after the opened file, suffixed `_1`, `_2`, ... without overwriting)
- Settings > PNG Export: adjustable render scale (integer from 1 to 3, default 1)
- Fix: the VTK graphic view now follows the dark theme

## 1.90

- Nouveaux icônes dans l'onglet résultats
- New icons in the result tab

## 1.89.3

- Correction de bugs & optimisation
- Bug fixes and optimisation

## 1.89

### Affichage des charges surfaciques & divers
- Choix des cas de charges et de l'échelle,
- Affichage graphique des efforts,
- Affichage des valeurs des charges dans l'onglet propriétés
- Ajouts d'icônes pour les fonctions `Parcourir` et `Effacer`
- Déplacement des barres de pourcentage en bas de la fenêtre

### Display of Planar Loads & misc.
- Select load cases and scale,
- Graphical display of forces,
- Display of load values in the properties tab
- Added icons for the `Browse` and `Delete` functions
- Moved the percentage bars to the bottom of the window

## 1.88

### URL API déplacée
URL Déplacée vers le menu Paramètres > Configuration

### API URL moved
URL moved to the Parameters > Configuration

## 1.87

### Mise à jour des icônes
Icônes plus simples et plus lisibles

### Icons update
More simple and more readable icons

## 1.86

### Affichage des charges linéaires
- Choix des cas de charges et de l'échelle,
- Affichage graphique des efforts et moments,
- Affichage des valeurs des charges dans l'onglet propriétés

### Display of Linear Loads
- Select load cases and scale,
- Graphical display of forces and moments,
- Display of load values in the properties tab

## 1.85

### Affichage des charges ponctuelles
- Choix des cas de charges et de l'échelle dans un onglet dédié,
- Affichage graphique des efforts et moments,
- Affichage des valeurs des charges dans l'onglet propriétés

### Display of Point Loads
- Select load cases and scale in a dedicated tab,
- Graphical display of forces and moments,
- Display of load values in the properties tab

## 1.84

### Sélection multiple
- Ajout d'une fonction de sélection multiple avec ctrl+clic gauche,
- Isolation sur sélection multiple,
- Visualisation des diagrammes sur une sélection multiple d'élement filaires.

### Multiple selection
- New multiple selection added via ctrl+left clic,
- Isolate function now supports multiple elements,
- Result visualisation for linear elements on a multime selection.

## 1.83

### Surfaciques
- Propriétés étendues : nombre de sommets, excentricité (et prise en compte de cette dernière dans les calculs), propriétés du maillage de l'élément,

### Planar elements
- New properties : number of vertex, excentricity (and considering it in FEM), mesh properties of the selected element.

## 1.82

### Amélioration de l'affichage des résultats sur les élément filaire
- Les diagrammes sont maintenant colorés,
- Correction de la position de l'affichage des valeurs min.

### Better result display for linear elements
- Diagramms are now colored,
- Bad min value display position fixed.

## 1.81

### Modification de la fonction Filtrer et ajout Parois
- Affichage du nombre d'éléments concernés par la sélection dans la boite de dialogue des filtres,
- Ajout de l'affichage des propriétés des parois.

### Changes to the Filter Function and Properties of loadareas
- Display of the number of elements affected by the selection in the filter dialog box,
- Addition of the display of loadarea properties.

## 1.80

### Affichage du maillage
- Publication du code,
- Ajout de l'affichage des mailles sur les éléments surfaciques si le modèle est déjà calculé.

### Diplay meshes on planar elements
- Code released,
- Added mesh display on planar elements if the model has already been calculated.

## v1.75

### Export IFC
- Ajout d'un menu pour Exporter le modèle en IFC.
- Inclu :
  - Éléments surfaciques (constants uniquement, les pentes ne sont pas prises en charge),
  - Appuis ponctuels/linéaires et surfaciques (Représentation uniquement),
  - Éléments filaires : Jarrets, sections constantes, variables, prise en charge des excentrements (standards, pas définis manuellement), sections composées, profilés minces (pour l'instant Z, Omega, Sigma)
- Manquant ou non pris en charge : Autres sections de profilés minces (C, L, Zeta, etc), certain catalogues de profilés métalliques peuvent avoir des dimensions incorrectes (utiliser de préférence le catalogue European profiles).

Si une section n'est pas prise en charge, elle sera affichée en tant que section rectangulaire.

### IFC Export
- Added a menu option to export the model to IFC.
- Includes:
  - Planar elements (constant cross-sections only; slopes are not supported),
  - Point/linear and planar supports (representation only),
  - Linear elements: Haunch, constant and variable cross-sections, support of eccentricities (standard, not manually defined), combined cross-sections, CF profiles (currently Z, Omega, Sigma)
- Missing or not supported: Other CF sections (C, L, Zeta, etc.); certain profile libraries may have incorrect dimensions (preferably use the European Profiles library).

If a section is not supported, it will be displayed as a rectangular section.

## v1.72

### Nouvelles fonctions
- Export des résultats **déplacements/efforts/contraintes** sur les éléments filaires au format **xlsx**
- Ajout d'une fonction afin d'afficher la vue 3D en perspective (fonctionnement d'origine, déforme légèrement la structure) ou 3D orthogonal (longueurs vraies)

## v1.72 (English version)

### New Features
- Export **displacements/forces/stresses** results for linear elements in **xlsx** format
- Added a feature to display the 3D view in perspective (default behavior, slightly distorts the structure) or orthogonal 3D (true lengths)

## v1.70g

### Hotfix
- Amélioration de la traduction

## v1.70

### Version anglaise / English version available
- Amélioration des dictionnaires (UI/Log/Error)
- Ajout d'une version anglaise

## v1.69

### Affichage des résultats sur les filaires
- Affichage des diagrammes de résultats (déplacements, efforts, contraintes),
- Affichage des valeurs min et max
- Ajout d'une fonction d'isolation des éléments

## v1.67

### Affichage des résultats sur les voiles
- Affichage des torseurs haut et bas
- Affichage des torseurs gauche et droite
- Affichage des dimensions du voile

## v1.66

### Affichage des résultats sur les appuis surfaciques
- Ajout de l'affichage des **torseurs** sur les appuis surfaciques
- Ajout de l'affichage de la position du centre de gravité de l'appui (graphique et texte)
- Correction d'un bug d'affichage en vue de dessus/dessous

## v1.65

### Affichage des résultats sur les appuis linéaires
- Ajout de l'affichage des **torseurs** sur les appuis linéaires.

## v1.64

### Optimisation graphique
- Ajout des de l'affichage **couleur par section**
- Ajout de raccourcis clavier pour les vues prédéfinies

## v1.63

### Optimisation #7
- Optimisation des fonctions de chargement.

## v1.62

### Optimisation #6
- UI : Découpage en blocs

## v1.61

### Optimisation #5
- Découpage extract_model_geometry(...) en une vraie pipeline lisible, avec des sous-fonctions dédiées pour les identifiants, les objets, la résolution des références, les cas/combinaisons, puis la construction de la géométrie finale.

## v1.60

### Optimisation #4
- Ajout de ResultsCaseEntry et ModelDataDict.
- Normalisation centralisée des listes, dictionnaires, booléens, compteurs et chemin du modèle via build_model_data(...).
- Construction plus homogène des entrées de cas/combinaisons via normalize_results_case_entry(...).

## v1.59

### Optimisation #3
- Ajout de ProjectSessionManager et de create_project_session(...).
- LoadModelWorker possède désormais sa propre session et la transmet à extract_model_geometry(...).
- LoadAnalysisResultsWorker ne reçoit plus seulement host, mais la session projet active, avec validation via can_read_results().
- MainWindow utilise self.project_session au lieu de manipuler directement current_open_project_path et current_open_project_has_results.

## v1.58

### Optimisation #2
- Ajout de AdvanceDesignApiClient.
- Centralisation de la logique HTTP dans ._post(...) avec gestion commune des erreurs.
- Conservation d’une compatibilité avec le code existant grâce à get_api_client(host) et aux wrappers historiques.

## v1.57

### Optimisation #1
- Suppression des installations automatiques de requests, PySide6, vtk et qt_material au runtime.
- Remplacement par des erreurs explicites si une dépendance manque, ce qui est plus propre pour un usage réel et pour PyInstaller.
- Ajustement de quelques except Exception vers des exceptions plus ciblées, notamment sur l’AppUserModelID Windows et l’arrêt du process serveur.

## v1.56

### Ajout d'un onglet Résultat
- Chargement des cas de charges et combinaisons,
- Vérification de la présence de résultats (et affichage de cette présence ou non dans le journal),
- Affichage des efforts et déplacement pour les appuis ponctuels.

## v1.53

### Passage vers qt-material
- Reconstruction de l'UI en qt-material pour un meilleur rendu.
- Correction de la boite de dialogue "Styles et épaisseurs"

## v1.52

### Filtre par épaisseur (éléments surfaciques)
- Ajout d'un troisième onglet **"Par épaisseur"** dans la boîte de dialogue de filtre, dédié aux éléments planaires.
- Correction visuelle : le trait barré de l'icône "Annuler filtre" est rendu avec un stylet de largeur 2 pour une meilleure lisibilité.

## v1.51

### Bouton "Annuler filtre"
- Ajout d'un bouton **Annuler filtre** (icône filtre barré) à côté du bouton Filtre existant.
- Un clic remet toutes les sections et tous les matériaux à l'état "tout sélectionné" et rafraîchit la vue.

### Mémorisation de l'onglet actif du dialogue de filtre
- Le dialogue `FilterDialog` rouvre sur le dernier onglet consulté (sections ou matériaux).

## v1.50

### Filtre structurel (sections / matériaux)
- Nouvelle boîte de dialogue **Filtre** avec deux onglets :
  - **Par section** — liste à cases à cocher affichée en grille 3 colonnes (éléments linéaires).
  - **Par matériaux** — liste à cases à cocher en colonne (éléments linéaires et planaires).
  - Boutons **Sélectionner tout / Désélectionner tout** sur chaque onglet.
- Nouveau bouton **Filtre** (icône entonnoir) dans la carte d'actions du panneau latéral.

## v1.49
### Modification de l'onglet métré
- Ajout d'un **ascenseur** quand la liste des sections ou des épaisseurs dépasse la taille de la fenêtre,
- Système de **repli/dépli** pour chaque bloc de métré

## v1.48
### Modification du menu Fichier
Ajout d'une entrée **"À propos"**
- Lien vers ce dépôt,
- Lien vers le dépôt de l'API,
- Lien vers le site de l'éditeur du logiciel Advance Design

---

## v1.47
### Métré par matériau
- Métré linéaire regroupé par matériau.
- Métré surfacique regroupé par matériau.
- Nouveaux tableaux de synthèse par matériau.

---

## v1.46
### Ergonomie
- Ajustements de l'interface.
- Optimisation de la navigation utilisateur.

---

## v1.45
### Refonte graphique
- Modernisation de l'interface.
- Amélioration de la lisibilité.
- Rationalisation des tableaux de métré.

---

## v1.44
### Métré avancé
- Métré des charges surfaciques.
- Gestion des densités matériaux.
- Amélioration du formatage des unités.
- Résolution d'objets via leurs identifiants API.

---

## v1.43
### Métré
- Introduction de l'onglet de métré.
- Calcul des longueurs cumulées.
- Calcul des surfaces cumulées.
- Calcul géométrique 3D des surfaces.
- Affichage des résultats dans des tableaux dédiés.

---

## v1.42
### Éléments surfaciques
- Affichage détaillé des propriétés des panneaux.
- Identification du type de panneau/paroi.
- Amélioration du formatage des dimensions.

---

## v1.41
### Interface
- Réorganisation interne des panneaux de propriétés.
- Optimisation de la mise en page.

---

## v1.40
### Relâchements
- Analyse détaillée des conditions de liaison aux extrémités.

---

## v1.39
### Angles
- Conversion automatique radians → degrés.
- Affichage plus lisible des orientations.

---

## v1.38
### Connexions et relâchements
- Identification des types d'éléments.
- Affichage des relâchements.
- Affichage des connexions.
- Conversion et normalisation des valeurs API.

---

## v1.37
### Éléments filaires
- Extraction des propriétés des barres.
- Récupération des matériaux.
- Récupération des sections.
- Affichage détaillé des informations techniques.

---

## v1.36
### Propriétés des appuis surfaciques
- Tableau détaillé des caractéristiques des appuis surfaciques.

---

## v1.35
### Propriétés des appuis linéaires
- Tableau détaillé des caractéristiques des appuis linéaires.

---

## v1.34
### Propriétés des appuis ponctuels
- Affichage détaillé des propriétés :
  - Nom
  - Type
  - Conditions de blocage
  - Paramètres techniques

---

## v1.33
### Sélection avancée
- Gestion des objets sélectionnables.
- Gestion des objets retirés/ajoutés dynamiquement.
- Amélioration du surlignage de sélection.

---

## v1.32
### Moteur graphique
- Refonte de la génération des acteurs VTK.
- Optimisation du rendu :
  - Lignes
  - Faces
  - Boucles
  - Appuis

---

## v1.31
### Sélection d'objets
- Introduction du système de sélection 3D.
- Sélection par clic.
- Mise en évidence des objets sélectionnés.
- Personnalisation du style de sélection.
- Sauvegarde de la configuration utilisateur.

---

## v1.29
### Ergonomie
- Ajustements du panneau auto-masquant.

---

## v1.28
### Interface
- Ajout d'un panneau auto-masquant.
- Gestion du verrouillage (pin) du panneau.
- Apparition/disparition automatique au survol.

---

## v1.27
### Journalisation
- Ajout du panneau de logs repliable.

---

## v1.26
### Thèmes
- Introduction d'un système de thèmes.
- Changement dynamique du thème.
- Amélioration du rendu des ouvertures dans les surfaces.

---

## v1.24
### Maintenance
- Corrections diverses.

---

## v1.23
### Serveur API
- Ajout d'une fenêtre de configuration du serveur API.
- Démarrage du serveur depuis l'application.
- Arrêt du serveur depuis l'application.
- Sélection du chemin de l'exécutable API.

---

## v1.21
### Ergonomie
- Barre de progression de chargement.
- Indication de l'avancement lors de l'ouverture du modèle.
- Icônes dédiées aux vues.
- Amélioration de la gestion de la transparence.

---

## v1.19
### Vues prédéfinies
- Vue avant.
- Vue arrière.
- Vue gauche.
- Vue droite.
- Vue dessus.
- Vue dessous.
- Compteurs dynamiques d'éléments affichés.

---

## v1.18
### Navigation
- Ajout du double-clic molette pour recentrage/navigation rapide.

---

## v1.17
### Stabilisation
- Corrections diverses.

---

## v1.16
### Personnalisation
- Personnalisation des couleurs :
  - Barres
  - Surfaces
  - Appuis
  - Charges
- Sélecteurs de couleurs intégrés.

---

## v1.15
### Rendu graphique
- Contrôle de la transparence des surfaces.
- Curseur de réglage de l'opacité.

---

## v1.14
### Journalisation
- Ajout d'un système de logs.
- Messages utilisateur structurés.
- Affichage/masquage des charges surfaciques.

---

## v1.13
### Charges
- Affichage des charges surfaciques.
- Outils de diagnostic API.
- Détection des projets déjà ouverts.
- Gestion améliorée des erreurs de connexion.

---

## v1.12
### Géométrie avancée
- Détection automatique des parois.
- Extraction des géométries planes.
- Contrôle individuel de l'affichage :
  - Parois
  - Appuis ponctuels
  - Appuis linéaires
  - Appuis surfaciques

---

## v1.11
### Appuis
- Affichage des appuis ponctuels.
- Affichage des appuis linéaires.
- Affichage des appuis surfaciques.
- Amélioration de l'identification des éléments du modèle.

---

## v1.10
### Paramétrage
- Ajout d'une fenêtre de configuration.
- Réglage des largeurs de lignes d'affichage.

---

## v1.09
### Interface
- Ajout d'un menu élargi facilitant l'accès aux commandes.

---

## v1.08
### Maintenance
- Corrections diverses.

---

## v1.07
### Visualisation
- Introduction de plusieurs modes d'affichage.
- Gestion centralisée de la visibilité des objets.
- Génération des faces pour les éléments surfaciques.

---

## v1.05
### Affichage
- Ajout d'un système d'affichage/masquage des marqueurs.

---

## v1.03
### Navigation 3D
- Nouveau mode de navigation orbitale contrainte.
- Amélioration du zoom.
- Amélioration du panoramique.
- Amélioration de la rotation de la caméra.
- Gestion plus fluide des événements souris.

---

## v1.02
### Maintenance
- Corrections et stabilisation générale.

---

## v1.01
### Première version
- Visualisation de modèles Advance Design.
- Affichage des éléments filaires et surfaciques.
- Navigation 3D de base.
