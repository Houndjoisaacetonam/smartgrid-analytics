# Mesures DAX du modèle sémantique SmartGrid

Créez une table vide nommée `_Mesures` (Accueil > Entrer des données > nom `_Mesures`, puis
supprimez la colonne une fois la première mesure créée) et rangez-y toutes les mesures, par
dossier d'affichage (volet Propriétés > Dossier d'affichage).

Les noms de tables supposent le renommage décrit dans `guide_powerbi.md` (Fait_Consommation,
Dim_Date, etc.).

## 1. Consommation

```dax
Conso kWh = SUM ( Fait_Consommation[kwh] )

Conso MWh = DIVIDE ( SUM ( Fait_Consommation[kwh] ), 1000 )

Conso N-1 = CALCULATE ( [Conso MWh], SAMEPERIODLASTYEAR ( Dim_Date[date] ) )

Variation % = DIVIDE ( [Conso MWh] - [Conso N-1], [Conso N-1] )

Conso HC MWh = CALCULATE ( [Conso MWh], Dim_Temps[est_heure_pleine] = FALSE () )

Part HC % =
DIVIDE (
    CALCULATE ( [Conso MWh], Dim_Temps[est_heure_pleine] = FALSE () ),
    [Conso MWh]
)

Part pointe soir % =
DIVIDE (
    CALCULATE ( [Conso MWh], Dim_Temps[tranche_horaire] = "Pointe soir" ),
    CALCULATE ( [Conso MWh], REMOVEFILTERS ( Dim_Temps ) )
)

-- Facteur de pointe : consommation moyenne de la demi-heure la plus chargée,
-- divisée par la consommation moyenne d'une demi-heure (1 = courbe plate).
Facteur de pointe =
VAR ParDemiHeure =
    ADDCOLUMNS ( VALUES ( Dim_Temps[id_temps] ), "@kwh", [Conso kWh] )
VAR Pointe = MAXX ( ParDemiHeure, [@kwh] )
VAR Moyenne = AVERAGEX ( ParDemiHeure, [@kwh] )
RETURN DIVIDE ( Pointe, Moyenne )

Conso moyenne par client kWh/jour =
DIVIDE ( [Conso kWh], [Clients desservis] * DISTINCTCOUNT ( Fait_Consommation[id_date] ) )
```

## 2. Finances

```dax
CA estimé FCFA = SUM ( Fait_Consommation[montant_estime] )

CA estimé M FCFA = DIVIDE ( [CA estimé FCFA], 1e6 )

CA N-1 M FCFA = CALCULATE ( [CA estimé M FCFA], SAMEPERIODLASTYEAR ( Dim_Date[date] ) )

Variation CA % = DIVIDE ( [CA estimé M FCFA] - [CA N-1 M FCFA], [CA N-1 M FCFA] )

Prix moyen FCFA/kWh = DIVIDE ( [CA estimé FCFA], [Conso kWh] )
```

## 3. Qualité de service

Le dénominateur de SAIDI et SAIFI est le nombre de clients desservis : clients ayant au moins une
mesure dans le contexte de filtre (période, zone, région). C'est plus juste que
`DISTINCTCOUNT ( Dim_Client[id_client] )`, que la zone ne filtre pas (Dim_Client n'est pas reliée
à Dim_Zone).

```dax
Clients desservis = DISTINCTCOUNT ( Fait_Consommation[id_client] )

Nb coupures = COUNTROWS ( Fait_Incidents )

-- Formule de l'énoncé
SAIDI =
DIVIDE (
    SUMX ( Fait_Incidents, Fait_Incidents[duree_minutes] * Fait_Incidents[nb_clients_impactes] ),
    [Clients desservis]
)

SAIFI = DIVIDE ( SUM ( Fait_Incidents[nb_clients_impactes] ), [Clients desservis] )

-- Durée moyenne d'une interruption vue par un client (CAIDI = SAIDI / SAIFI)
CAIDI min = DIVIDE ( [SAIDI], [SAIFI] )

SAIDI N-1 = CALCULATE ( [SAIDI], SAMEPERIODLASTYEAR ( Dim_Date[date] ) )
```

Attention : un filtre sur le segment de clientèle réduit les clients desservis mais pas les
coupures (Fait_Incidents n'est pas reliée aux clients). Sur la page technique, n'utilisez donc pas
de segment « type de client » avec SAIDI/SAIFI.

## 4. Lutte contre les pertes

```dax
Compteurs actifs = COUNTROWS ( SUMMARIZE ( Fait_Consommation, Dim_Compteur[id_compteur] ) )

Compteurs suspects = DISTINCTCOUNT ( Compteurs_Suspects[id_compteur] )

Taux compteurs suspects % = DIVIDE ( [Compteurs suspects], [Compteurs actifs] )

Baisse moyenne % = DIVIDE ( AVERAGE ( Compteurs_Suspects[baisse_pct] ), 100 )

-- kWh « perdus » estimés sur les semaines en alerte (attendus - mesurés)
kWh manquants estimés =
SUMX ( Compteurs_Suspects, Compteurs_Suspects[kwh_attendus] - Compteurs_Suspects[kwh_semaine] )
```

## 5. Météo

```dax
-- CROSSFILTER : la relation Fait_Consommation -> Dim_Meteo est à sens unique ; sans lui,
-- un filtre sur Dim_Date n'atteindrait pas Dim_Meteo (même température pour tous les jours).
Température moyenne =
CALCULATE (
    AVERAGE ( Dim_Meteo[temperature] ),
    CROSSFILTER ( Fait_Consommation[id_meteo], Dim_Meteo[id_meteo], Both )
)

Pluie mm =
CALCULATE (
    SUM ( Dim_Meteo[precipitations_mm] ),
    CROSSFILTER ( Fait_Consommation[id_meteo], Dim_Meteo[id_meteo], Both )
)
```

## 6. Code couleur des cartes KPI (mise en forme conditionnelle)

Dans une carte : Format > Valeur de légende > `fx` > Mise en forme selon : valeur de champ,
puis choisir la mesure de couleur. Les seuils sont ceux des fiches KPI (`docs/fiches_kpi.md`).

```dax
Couleur Variation =
SWITCH (
    TRUE (),
    ISBLANK ( [Variation %] ), "#7F8C8D",
    [Variation %] < 0 || [Variation %] > 0.12, "#C0392B",      -- rouge
    [Variation %] >= 0.03 && [Variation %] <= 0.08, "#1E8449", -- vert : croissance maîtrisée
    "#D68910"                                                  -- orange
)

Couleur SAIDI =
SWITCH ( TRUE (), [SAIDI] <= 1500, "#1E8449", [SAIDI] <= 2500, "#D68910", "#C0392B" )

Couleur SAIFI =
SWITCH ( TRUE (), [SAIFI] <= 15, "#1E8449", [SAIFI] <= 25, "#D68910", "#C0392B" )

Couleur Facteur de pointe =
SWITCH ( TRUE (), [Facteur de pointe] <= 1.6, "#1E8449", [Facteur de pointe] <= 1.8, "#D68910", "#C0392B" )

Couleur CA =
VAR Objectif = 700   -- M FCFA pour une année entière
RETURN SWITCH ( TRUE (), [CA estimé M FCFA] >= Objectif, "#1E8449",
                         [CA estimé M FCFA] >= 0.95 * Objectif, "#D68910", "#C0392B" )

Couleur Part HC =
SWITCH ( TRUE (), [Part HC %] >= 0.25, "#1E8449", [Part HC %] >= 0.20, "#D68910", "#C0392B" )

Couleur Suspects =
SWITCH ( TRUE (), [Taux compteurs suspects %] <= 0.02, "#1E8449",
                  [Taux compteurs suspects %] <= 0.04, "#D68910", "#C0392B" )
```

Les seuils de SAIDI ci-dessus s'appliquent à une année entière. Sur un mois, divisez-les par 12.

## 7. Titres formulés comme des messages

```dax
Titre pointe =
"La pointe du soir représente " &
FORMAT ( CALCULATE ( [Part pointe soir %], Dim_TypeClient[segment] = "Ménage" ), "0 %" ) &
" de la consommation des ménages"

Titre variation =
"La consommation " & IF ( [Variation %] >= 0, "progresse de ", "recule de " ) &
FORMAT ( ABS ( [Variation %] ), "0.0 %" ) & " par rapport à l'année précédente"

Titre SAIDI =
"Un client a subi en moyenne " & FORMAT ( [SAIDI], "0" ) & " minutes de coupure"

Titre suspects =
FORMAT ( [Compteurs suspects], "0" ) & " compteurs suspects, soit " &
FORMAT ( [Taux compteurs suspects %], "0.0 %" ) & " du parc actif"
```

Pour un titre dynamique : sélectionnez le visuel > Format > Général > Titre > `fx` > Valeur de
champ > la mesure de titre.

Pour `Titre pointe`, la mesure doit être évaluée sur les ménages : utilisez-la dans un visuel
filtré sur le segment « Ménage », ou remplacez `[Part pointe soir %]` par
`CALCULATE ( [Part pointe soir %], Dim_TypeClient[segment] = "Ménage" )`.
