# Orari di tram e filobus a Milano

Gli orari previsti di tram e filobus ATM, un file per palina in `paline/`, pronti da leggere da una pagina web.

Un controllo giornaliero scarica il GTFS del Comune di Milano quando ne esce uno nuovo e rigenera i file. Il formato è descritto all'inizio di `script/orari.py`.

Sono orari previsti, non attese in tempo reale. Questo progetto non è di ATM né del Comune.

## Fonte e licenza dei dati

[Orari del trasporto pubblico locale nel Comune di Milano](https://dati.comune.milano.it/dataset/ds929-orari-del-trasporto-pubblico-locale-nel-comune-di-milano-in-formato-gtfs), Comune di Milano / AMAT, licenza [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/deed.it). I dati sono stati ridotti a tram e filobus e convertiti in un altro formato.
