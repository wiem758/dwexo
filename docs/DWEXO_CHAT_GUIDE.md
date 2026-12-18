# 🏦 DWEXO Chat Agent - Interface Complète

## 📋 Résumé de la Mise à Jour

Vous disposez maintenant d'une **interface de chat moderne et complète** pour votre agent financier DWEXO avec:

### ✨ Fonctionnalités Principales

#### 1. **Interface Utilisateur Améliorée**
- 🎨 Thème moderne dark mode inspiré de ChatGPT
- 💬 Messages en temps réel avec animations fluides
- 📊 Cartes de transaction avec affichage détaillé des données
- 🎯 Historique des sessions dans la barre latérale
- 📱 Design responsive (mobile, tablette, desktop)

#### 2. **Support Multilingue Automatique**
L'agent détecte automatiquement la langue:
- 🇫🇷 **Français** - Détection par défaut
- 🇬🇧 **English** - Mots-clés: "paid", "transfer", "invoice", etc.
- 🇸🇦 **العربية (Arabe)** - Caractères arabes détectés
- 🇹🇳 **دارجة تونسية (Dialecte tunisien)** - Mots-clés: "شنية", "متاعك", etc.

**Exemple:**
```
Utilisateur FR: "Payer un fournisseur 500 TND"
Utilisateur EN: "Pay supplier 500 dinars"
Utilisateur AR: "صراحة شحال عندنا فالصندوق؟"
→ Agent répond dans la même langue!
```

#### 3. **Classification Automatique des Transactions**
L'utilisateur n'a **PAS besoin de préciser** le type de transaction:

```
Input: "Payer Dupont 1000 TND en espèce"
↓ L'agent comprend automatiquement:
- Type: DÉBIT (sortie d'argent)
- Montant: 1000 TND
- Bénéficiaire: Dupont
- Mode: Espèce
```

```
Input: "Encaisser 5000 TND du client ABC"
↓ L'agent comprend automatiquement:
- Type: CRÉDIT (entrée d'argent)
- Montant: 5000 TND
- Client: ABC
```

```
Input: "Virer 2000 TND à la caisse principale"
↓ L'agent comprend automatiquement:
- Type: TRANSFERT
- Montant: 2000 TND
- Destination: Caisse principale
```

#### 4. **Affichage des Résultats**
Après chaque opération, une **fiche de transaction** s'affiche:

```
┌─────────────────────────────────────┐
│ DÉBIT                   500 TND      │
├─────────────────────────────────────┤
│ Fournisseur: ACME Corp              │
│ Mode: Chèque                        │
│ État: En attente                    │
│ Caisse: Caisse 1                    │
└─────────────────────────────────────┘
```

## 🎯 Guide d'Utilisation

### Analyse d'une hausse des dépenses (version initiale)

L'agent peut comparer les montants des factures OCR enregistrées sur deux
périodes consécutives de même durée (30 jours par défaut, de 7 à 365 jours).
Les résultats sont séparés par devise et signalent les fournisseurs dont le
montant total facturé a augmenté. Le graphe n'autorise ici que les outils
déclarés dans sa liste interne; aucune recherche web n'est encore activée.

L'analyse est aussi disponible via `GET /tools/depenses/evolution?jours=30`.
L'endpoint exige l'en-tête `X-API-Key` et accepte une période de 7 à 365 jours.

Exemple : « Analyse l'évolution des dépenses fournisseurs sur les 30 derniers
jours et recommande les vérifications à faire. »

Cette première version ne lit pas encore le plan de la société ni les sources
de marché tunisiennes. Les factures enregistrées ne suffisent pas à confirmer
une hausse de prix unitaire sans détail des produits et des quantités, et une
hausse de montant ne constitue pas une preuve de fraude. L'agent doit présenter
ces limites et proposer des vérifications factuelles (contrats, devis,
quantités et prix unitaires).

### Moteur de recouvrement clients (calcul métier uniquement)

Le moteur déterministe se trouve dans `mcp_server/services/collections_service.py`;
ses contrats d'entrée et de sortie sont définis dans
`mcp_server/schemas/collections_schemas.py`. Il attend un jeu normalisé de
factures clients, profils et historiques, instruments impayés, ainsi que les
indicateurs de chiffre d'affaires nécessaires au DSO.

Il calcule les restes dus (TTC moins paiements rapprochés et avoirs imputés),
la balance âgée par client et devise (non échu, 0-30, 31-60, 61-90, +90 jours,
échéance à compléter), le DSO si solde client et chiffre d'affaires crédit sont
fournis, puis un score explicable. Les poids initiaux sont 35 % retard,
30 % montant, 25 % signaux d'historique et 10 % temps depuis la dernière
relance; les critères absents sont exclus et le score est normalisé sur les
critères disponibles. Le montant n'est comparé au seuil de référence que pour
TND; les devises sont classées séparément.

Le sous-score de risque est la moyenne des signaux disponibles : chèques
impayés (50 points par incident, plafonné à 100), promesses non tenues
(34 points par incident, plafonné à 100), retard moyen (référence 90 jours) et
part de paiements partiels (pourcentage converti sur 100). Les niveaux de
relance suivent les seuils du cahier des charges (préventif à 3 jours,
amical 1-7 jours, ferme 8-30, échéancier 31-45, mise en demeure à valider
46-60, contentieux à valider au-delà de 60 jours ou en présence d'un
instrument impayé). Ces coefficients sont des valeurs initiales et doivent
être validés par l'entreprise avant un usage opérationnel.

Les échéances manquantes, litiges et paiements probables non rapprochés sont
signalés et suspendus de la relance de la facture concernée. Les chèques
impayés suggèrent une escalade à validation humaine, sans action légale
automatique. Le service ne rédige ni n'envoie de message et ne rapproche aucune
écriture. Aucun connecteur de données clients n'étant disponible dans cette
étape, ce moteur n'est pas encore exposé comme endpoint ni appelé par
LangGraph; ses données d'entrée doivent provenir d'une source comptable fiable
avant l'intégration.

### Contrôle de risque des factures fournisseurs (MVP OCR)

Le rapport est disponible via `GET /tools/risque-factures/{facture_id}/analyser`
avec l'en-tête `X-API-Key`. Le graphe peut l'appeler via l'outil
`analyser_risque_facture`. Le rapport compare les factures OCR du même
fournisseur et de la même devise; il ne prétend pas disposer de l'historique
des paiements effectués.

Le contrôle de montant calcule un Z-score de population après au moins cinq
factures historiques comparables. Les doublons exacts normalisent le numéro de
facture et exigent même fournisseur, montant et devise; les rapprochements
approximatifs utilisent la similarité du numéro, du montant et de la date, et
restent des candidats à vérifier. Les contrôles RIB enregistré, statut de
paiement, ancienneté officielle du fournisseur et texte brut de facture sont
signalés comme indisponibles, car ces données ne sont pas présentes dans le
dépôt actuel. Un résultat indéterminé ou faible sur des contrôles incomplets ne
signifie donc pas que la facture est sûre.

La configuration peut être surchargée par la variable d'environnement
`FRAUD_RISK_CONFIGURATION` au format JSON. Exemple :
`{"zscore_surveillance":2.5,"zscore_renforce":3.5,"minimum_factures_historique":8}`.
Les seuils par défaut reprennent les valeurs indicatives du cahier des charges
(2/3 écarts-types et points 40/20/10/20/10); ils doivent être validés par
l'entreprise.

Cet outil est en lecture seule : un doublon exact peut recommander de suspendre
la préparation du paiement, mais aucun statut n'est modifié et aucun virement
n'est bloqué ou autorisé par le système. La vérification humaine et un
connecteur vers le statut réel de paiement sont nécessaires avant tout contrôle
opérationnel.

### Préparation TVA et retenue à la source (MVP achats OCR)

Le rapport JSON est disponible via
`GET /tools/declarations-fiscales/tva?mois=11&annee=2026` et son export CSV via
`GET /tools/declarations-fiscales/tva/export.csv?mois=11&annee=2026`. Ces
endpoints exigent l'en-tête `X-API-Key`. Le graphe peut lancer l'analyse avec
l'outil `preparer_declaration_tva(mois, annee)`.

Cette version additionne par devise les montants HT, TVA et TTC explicitement
extraits des factures d'achat OCR. Elle signale les champs manquants, les
indicateurs OCR à vérifier et les écarts entre HT + TVA et TTC. Le taux affiché
est uniquement observé à partir des montants de la facture; aucun taux légal
n'est appliqué ou validé.

Les factures de vente et les règles fiscales ne sont pas connectées. La TVA
collectée, la TVA déductible, la TVA nette à payer et la retenue à la source ne
sont donc pas calculées. Le rapport est préparatoire, requiert une vérification
comptable et ne constitue pas une déclaration fiscale ni un dépôt.

### Suivi des chèques et effets à échéance (MVP lecture seule)

Le rapport est disponible via
`GET /tools/echeances/rapport?mois=12&annee=2026`, protégé par `X-API-Key`.
Dans le graphe LangGraph, l'outil `consulter_echeances_financieres` appelle
cet endpoint; sans période fournie, il demande le mois courant. Il renvoie le
statut séparé des sources à payer, à encaisser, des soldes bancaires et des
soldes de caisses.

Pour l'instant, aucun endpoint confirmé n'alimente les chèques/effets à payer
ou à encaisser ni les soldes de caisses. L'endpoint bancaire
`/bank-account/all?trend=false&months=0` est identifié, mais son contrat JSON
n'est pas vérifié : ses données ne sont donc pas interprétées. Ces sources
retournent `not_available`; aucun montant fictif n'est présenté. En conséquence,
le calendrier, les risques et la prévision de trésorerie ne sont pas calculés.
Le système n'effectue ni paiement ni encaissement.

### Factures en devises EUR/USD (MVP lecture analytique)

Le rapport est disponible via
`GET /tools/factures-devises/{facture_id}/analyser` avec `X-API-Key`. Il lit
la facture OCR enregistrée, vérifie la devise, le montant TTC et l'échéance,
puis calcule les scénarios ±5 %, ±2 % et neutre uniquement si un taux est
explicitement fourni avec sa source. Le taux saisi n'est pas présenté comme un
taux BCT ou bancaire.

Dans LangGraph, l'outil `analyser_facture_devise(facture_id, taux, source)`
appelle ce rapport. Gemini ne calcule aucun montant : il explique les résultats
du code et les limites des sources. Aucun contexte web, historique BCT,
historique réel des gains/pertes de change, solde de trésorerie, prévision
de trésorerie ou IBAN fournisseur n'est disponible dans cette version. Aucun
ordre de paiement n'est créé et aucun montant n'est exécuté ou modifié sans
fonctionnement explicite de confirmation humaine.

### Écarts budget vs réel par département

L'endpoint `POST /tools/budgets/comparer` reçoit un JSON normalisé contenant
mois, année, budgets par département, dépenses réelles par département et
données optionnelles par catégorie. Il exige `X-API-Key`. Le service Python
calcule l'écart en devise, l'écart en pourcentage et identifie les
départements en dépassement. Un budget nul produit un pourcentage `null`
au lieu d'une division par zéro.

LangGraph autorise l'outil `analyser_ecarts_budget(demande_json)`. Gemini
collecte uniquement les données connues, transmet le JSON à l'outil et explique
ensuite les chiffres; Gemini ne calcule pas les écarts. Aucun endpoint DWEXO
de budgets par département n'est confirmé dans cette version. Les budgets ou
dépenses absents sont donc marqués `not_available`, jamais remplacés par des
données fictives.

Le rapport peut également restituer les écarts par catégorie lorsqu'ils sont
fournis. Une catégorie en dépassement constitue un signal à vérifier; elle ne
prouve pas la cause. Cette fonction ne modifie aucun budget ni aucune dépense.

### Contrôle d'une facture avant paiement

Le endpoint `POST /tools/factures/controle-prepaiement` reçoit un
`DemandeControleAvantPaiement` contenant l'identifiant OCR, les données fiscales
validées facultatives, les lignes de commande, les lignes de livraison et les
lignes de facture à comparer. Il exige `X-API-Key`. Le service vérifie les
montants HT/TVA/TTC, recherche les doublons à partir du dépôt OCR existant,
puis compare les lignes fournies avec le bon de commande et la réception.

Le graphe LangGraph autorise l'outil
`controler_facture_avant_paiement(demande_json)`. Gemini explique les anomalies
et les données manquantes, mais aucun taux fiscal ni montant n'est inventé.
Un doublon exact, une différence arithmétique ou une quantité livrée insuffisante
met le dossier en état bloqué ou à valider selon le contrôle. Les bons de
commande, les livraisons, les taux fiscaux validés et les statuts de paiement
non connectés restent indisponibles.

Ce MVP ne crée aucun ordre réel, n'exécute aucun paiement et ne remplace pas
la confirmation humaine ni le circuit d'autorisation DWEXO.

### Pour l'Utilisateur Final

1. **Nouvelle conversation** - Cliquez sur le bouton `+` dans le sidebar
2. **Suggestions** - Cliquez sur l'une des suggestions préremplies
3. **Saisie libre** - Tapez votre demande en n'importe quelle langue
4. **Envoi** - Appuyez sur `Entrée` ou cliquez sur le bouton `➤`
5. **Historique** - Consultez votre historique dans le sidebar

### Exemples de Commandes

**Français:**
- "Payer un fournisseur 1500 TND"
- "Encaisser 3000 TND du client Dupont"
- "Transférer 5000 TND vers la caisse secondaire"
- "Affiche le solde de mes caisses"

**English:**
- "Pay vendor 500 dinars in cash"
- "Receive 2000 dinars from client Smith"
- "Transfer 1000 TND to main cashier"
- "Show unpaid invoices"

**العربية:**
- "صراحة شحال دفعنا للمورد الساعة؟"
- "قبضنا 2000 دينار من ابراهيم"
- "حول 500 دينار للصندوق الثاني"
- "كم عندنا فالصندوق؟"

## 🔧 Configuration Technique

### Frontend (Angular 17)

**Fichiers Modifiés:**
- `chat.component.ts` - Logique du chat avec historique des sessions
- `chat.component.html` - Template moderne avec support multilingue
- `chat.component.scss` - Styling dark mode responsive
- `agent.service.ts` - Service HTTP avec détection de langue
- `transaction.model.ts` - Modèles TypeScript (ChatMessage, TransactionData, etc.)

**Technologies Utilisées:**
- Angular 17 (standalone components)
- CUSTOM_ELEMENTS_SCHEMA pour Web Components
- SCSS moderne avec animations
- RxJS pour l'async/await

**Lancer le serveur de développement:**
```bash
cd docs/frontend
npm install
npm start
# Accédez à http://localhost:55541
```

### Backend Python (MCP Agent)

Assurez-vous que le backend MCP Agent tourne sur le **port 8000**:

```bash
cd agent
python -m uvicorn api.main:app --host 0.0.0.0 --port 8000
```

**Endpoint attendu:** `POST /chat`
```json
{
  "message": "Payer un fournisseur 500 TND",
  "session_id": "sess_1234567890_abcdef",
  "language": "fr"
}
```

**Réponse attendue:**
```json
{
  "response": "Transaction de 500 TND créée vers le fournisseur...",
  "session_id": "sess_1234567890_abcdef",
  "transaction_data": {
    "id": "tx_001",
    "type_transaction": "debit",
    "montant": 500,
    "devise": "TND",
    "etat": "En attente",
    "fournisseur_nom": "ACME Corp",
    "mode_paiement": "Chèque"
  },
  "success": true
}
```

## 📊 Architecture

```
┌─────────────────────────────────────────────────────┐
│           Frontend Angular 17                        │
│  ┌───────────────────────────────────────────────┐  │
│  │  ChatComponent                                │  │
│  │  - Messages avec animation                    │  │
│  │  - Historique des sessions                    │  │
│  │  - Cartes de transaction                      │  │
│  │  - Support multilingue                        │  │
│  └───────────────────────────────────────────────┘  │
│           ↓ HTTP POST /chat                          │
├─────────────────────────────────────────────────────┤
│           Backend FastAPI (Port 8000)               │
│  ┌───────────────────────────────────────────────┐  │
│  │  Agent MCP DWEXO                              │  │
│  │  - Classification automatique (débit/crédit)  │  │
│  │  - Réponse multilingue                        │  │
│  │  - Extraction de données transaction          │  │
│  │  - Appel aux tools MCP                        │  │
│  └───────────────────────────────────────────────┘  │
│           ↓ Appels aux tools                         │
├─────────────────────────────────────────────────────┤
│        Base de Données + Graphe KG                   │
│  - Transactions                                      │
│  - Caisses                                           │
│  - Clients/Fournisseurs                              │
│  - Sessions de chat                                  │
└─────────────────────────────────────────────────────┘
```

## 🎨 Thème & Couleurs

**Palette Dark Mode:**
- Fond principal: `#0a0a0a`
- Sidebar: `#0d0d0d`
- Surface: `#2d2d2d`
- Accent primaire: `#667eea` (Violet bleu)
- Accent secondaire: `#764ba2` (Violet)
- Texte primaire: `#e4e4e4`
- Texte secondaire: `#9d9d9d`

**Couleurs de Transaction:**
- 🔴 **Débit:** Rouge (`#ef4444`)
- 🟢 **Crédit:** Vert (`#10b981`)
- 🔵 **Transfert:** Bleu (`#3b82f6`)

## 🚀 Prochaines Étapes

1. **Intégration Backend** - Assurez-vous que l'endpoint `/chat` du backend retourne les données correctes
2. **Tests** - Testez avec différentes langues et types de transactions
3. **Optimisations** - Amélioration des performances et caching
4. **Authentification** - Ajouter l'authentification utilisateur si nécessaire
5. **Notifications** - Ajouter les notifications Push/Desktop

## 📞 Support

Pour des questions ou problèmes:
- Vérifiez que le backend tourne sur le port 8000
- Ouvrez la console du navigateur (F12) pour voir les erreurs
- Consultez les logs du backend FastAPI

---

**DWEXO Chat Agent v1.0** © 2025
