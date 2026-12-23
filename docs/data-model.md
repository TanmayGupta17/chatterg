# ChatterG data model

There are no accounts, so there is no User entity. Personal data is rejected before anything is saved.

```mermaid
erDiagram
    Scheme ||--o{ SchemeSource : "has"
    Source ||--o{ SchemeSource : "covers"
    Source ||--|{ SourcePassage : "contains"
    SourcePassage |o--o{ QuestionResult : "supports answer"
    Source |o--o{ QuestionResult : "is educational link for"

    Scheme { uuid id PK
      string name }
    Source { uuid id PK
      string title
      string url
      date lastUpdatedOn }
    SchemeSource { uuid schemeId PK, FK
      uuid sourceId PK, FK }
    SourcePassage { uuid id PK
      uuid sourceId FK
      text text }
    QuestionResult { uuid id PK
      text questionText
      enum outcome
      text answerText
      uuid passageId FK
      uuid educationalSourceId FK }
```

| Outcome | `answerText`, `passageId` | `educationalSourceId` |
|---|---|---|
| `answered` | required | empty |
| `declined` | empty | required |
| `not_found` | empty | empty |

A `Source` row is one dated version of an official page. When a page changes, a new row is added and the old one stays,
so an answer saved earlier still shows the date that applied when it was written.

Fixed interface text (the decline sentence, suggested questions, not-found message and AMFI link) lives in
`public/app.js`. Search hints and evidence in `data/sources.json` are build inputs, not entities.

Both checked facts and automatic chunks are `SourcePassage` rows. An LLM-written answer cites exactly one of them.
