Coatinc Verzinkerij – Planning Optimizer v1.0
=============================================

DOEL
----
Optimaliseert de dagelijkse mix van segmenten (Constructie / Serie / Maatwerk en toelevering)
zodat de manuur/ton zo stabiel en laag mogelijk is over de planningshorizon.

STARTEN
-------
1. Zorg dat Python 3.11+ is geïnstalleerd.
2. Dubbelklik op start_planner.bat (of voer uit in terminal: streamlit run app.py)
3. Open de browser op http://localhost:8501

VERWACHTE INPUT (Power BI export)
----------------------------------
Excel-bestand met minimaal de kolommen:
  - Nummer              : order-ID
  - Gewicht [kg]        : gewicht per order
  - Segment             : Constructie / Serie / Maatwerk en toelevering
  - Aanleverdatum       : vroegst beschikbare datum
  - Leverdatum (naar klant) : uiterste leverdatum
  - Type order          : Definitief / Reservering
  - Verzinkt?           : filter op 'Verzinkt'
  - Poetscategorie      : 'Geen' = alleen verzinken, anders = verzinken + poetsen
  - Verzinkdatum corr.  : huidige geplande verzinkdatum (= de "oude planning")

INSTELLINGEN SIDEBAR
--------------------
- Max KG per dag        : capaciteitsplafond (standaard 110.000 kg)
- Manuur/ton per segment: pas de relatieve arbeidsintensiteit aan per segment
                          (Constructie laag, Maatwerk hoog)
- Variant               : Alleen verzinken (leverdatum − 2 werkdagen) 
                          of Verzinken + poetsen (leverdatum − 3 werkdagen)
- Fixeer morgen/overmorgen: sluit de eerst komende werkdag(en) af van herplanning
- Feestdagen/sluitingsdagen: NL-feestdagen vooringevuld, zelf aanpasbaar

OPTIMIZER METHODES
------------------
1. Heuristiek – Laagste manuur/ton variatie (aanbevolen)
   Wijst orders toe aan de dag waarbij de dagelijkse manuur/ton het dichtst bij
   het globale gemiddelde blijft → stabiele werkdruk per dag.

2. Heuristiek – Vroegste deadline eerst (basis)
   Sorteert op vroegste uiterste datum en plant zo vroeg mogelijk → veilig,
   maar minder geoptimaliseerd qua segmentmix.

OUTPUT TABS
-----------
1. KPI vergelijking    : oud vs. nieuw, gemiddelde en spreiding manuur/ton + KG/dag
2. Dagoverzicht Nieuw  : per dag: KG, segmentverdeling, belading, est. manuur/ton
3. Dagoverzicht Oud    : idem voor de bestaande planning
4. Detailplanning      : per order: huidige + nieuwe verzinkdatum + poetsdatum
5. Niet planbaar       : orders die niet ingepland konden worden + reden
6. Instellingen        : alle actieve parameters

DOWNLOAD
--------
Download-knop onderaan de pagina exporteert een opgemaakt Excel-bestand met alle sheets.

VERSIEHISTORIE
--------------
v1.0 – Initiële versie voor verzinkerij (segmentmix-optimizer)
