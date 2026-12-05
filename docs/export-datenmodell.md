# Datenmodell des Anno-117-JSON-Exports

Das Diagramm beschreibt den interpretierten Export von `export-json` bzw.
`export_save` (Formatversion 1), nicht sämtliche Rohdaten des Spielstands.
Die Beziehungen zeigen die Verschachtelung im JSON; sie sind keine Zusicherung
eindeutiger Datenbankschlüssel. `array` und `map` bezeichnen JSON-Sammlungen.
Einige Felder können `null` sein.

```mermaid
erDiagram
    EXPORT ||--o{ SESSION : sessions
    EXPORT ||--o{ TRADE_EVENT : trade_events
    EXPORT ||--o{ ITEM_SUMMARY : trade_summary_by_item
    EXPORT ||--o{ ROUTE_SUMMARY : trade_summary_by_route
    EXPORT ||--o{ SHIP : ships
    EXPORT ||--o{ PARTICIPANT : participants
    EXPORT ||--o{ USER_TEXT : user_texts
    SESSION ||--o{ PLAYER_ISLAND : player_islands
    SESSION ||--o{ STORAGE_TREND : storage_trends
    SESSION ||--o{ ROUTE_DEFINITION : trade_route_definitions
    ROUTE_DEFINITION ||--o{ TRANSPORT_TASK : tasks
    STORAGE_TREND ||--|| POINT_SERIES : points
    TRADE_EVENT ||--|| ITEM : item
    TRADE_EVENT ||--o| TRADE_PARTNER : partner
    ITEM_SUMMARY ||--|| ITEM : item

    EXPORT {
        int format_version
        string game
        string locale
        int player_id
    }
    SESSION {
        string session_id
        string name
        int_array area_manager_ids
    }
    PLAYER_ISLAND {
        string city_name
        string resolved_name
    }
    STORAGE_TREND {
        string island_name
        string resolved_island_name
        int product_guid
        string product_name
        int last_point_tick
        int estimation
        int latest
        int peak
    }
    POINT_SERIES {
        int capacity
        int size
        int_array samples
        int latest
        int peak
        float mean
        float slope
    }
    ROUTE_DEFINITION {
        int ship_id
        int route_hash
        int round_travel
        int establish_time
    }
    TRANSPORT_TASK {
        int from_key
        int to_key
        int product_guid
        string product_name
        int balance_raw
    }
    TRADE_EVENT {
        int timestamp_tick
        int amount
        int total_price
        string route_id
        string route_name
        string session_id
        string island_name
        string source_method
    }
    ITEM {
        int guid
        map names
        string category
    }
    TRADE_PARTNER {
        string id
        string display_name
        string kind
    }
    ITEM_SUMMARY {
        int bought
        int sold
        int net_qty
        int net_gold
        int event_count
        int last_seen_tick
    }
    ROUTE_SUMMARY {
        string route_id
        string partner_kind
        int bought
        int sold
        int net_gold
        int event_count
        int last_seen_tick
        string route_name
    }
    SHIP {
        string session_id
        int object_id
        int asset_guid
        int owner_profile
        string owner_name
        int meta_id
        int route_id
        int name_guid
        int name_iterator
        string name
    }
    PARTICIPANT {
        int profile_id
        int meta_id
        string company_name
        string name
    }
    USER_TEXT {
        string key
        string text
    }
```

## Einordnung der Beziehungen

- **Session:** Inseln, Lagerverläufe und Routendefinitionen sind in der Session
  eingebettet. Schiffe und Handelsereignisse stehen auf Exportebene und tragen
  eine `session_id`; bei Ereignissen kann sie fehlen.
- **Insel und Lager:** `island_name` verweist auf den gespeicherten
  Inselbezeichner innerhalb einer Session. `resolved_name` und
  `resolved_island_name` sind, soweit bekannt, ursprüngliche Spielnamen;
  sie sind keine zuverlässige Zuordnung benutzerdefinierter Namen.
- **Waren:** Handelsereignisse und Warenzusammenfassungen enthalten jeweils ein
  eigenes `item`-Objekt mit GUID und Sprach-Namen. Lagerverläufe und
  Transportaufgaben tragen stattdessen `product_guid` und `product_name`;
  ein zentraler Warenkatalog wird nicht exportiert.
- **Handel:** `amount` ist beim Kauf positiv und beim Verkauf negativ;
  `total_price` ist bei Geldeingang positiv und bei Geldausgang negativ.
  Zusammenfassungen werden aus Ereignissen berechnet: nach Waren-GUID bzw.
  nach `(route_id, partner_kind)`, über alle Sessions hinweg.
- **Teilnehmer und Schiffe:** `owner_profile` kann einer `profile_id`
  entsprechen, muss aber nicht auf einen exportierten Teilnehmer verweisen.
  Ein Handelspartner ist nicht zwingend ein Teilnehmer; nur bei `kind=passive`
  kann seine numerische `id` eine Profil-ID bezeichnen.
- **Routen:** Eine Schiffs-`route_id` ist eine aktuelle Zuordnung, während
  Ereignisse die Handelshistorie enthalten. Routen-IDs dürfen nur innerhalb
  desselben Besitzerprofils zugeordnet werden. Die Routendefinitionen können
  auch andere Teilnehmer betreffen; ein Besitzerprofil wird dort nicht
  exportiert. `ship_id` der Definition ist nicht als `object_id` eines
  Schiffs ausgewiesen. `from_key` und `to_key` sind interne Schlüssel und
  bislang nicht zuverlässig Inseln zugeordnet.
- **Lagerpunkte:** `samples` enthält die Werte von alt nach neu. `latest` und
  `peak` sind zusätzlich zum `points`-Objekt auch am Lagerverlauf enthalten.
- **Texte:** `user_texts` enthält unklassifizierte gespeicherte Texte. Eine
  Zuordnung zu Inseln, Schiffen oder anderen Objekten wird nicht exportiert.
  `key` ist ein hexadezimaler Acht-Byte-Schlüssel in gespeicherter Reihenfolge.

Sessions tragen feste, indexbasierte Namen statt aus dem Spielstand gelesener
Namen. Unbekannte Namen und andere optionale Werte können ungelöst bleiben;
die Historie ist auf die im Spielstand erhaltenen Daten begrenzt.
