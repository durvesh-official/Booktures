# Architecture
```mermaid
flowchart TD
    A[User] <--> B[Streamlit Frontend]
    B <--> C[FastAPI Controller]
    subgraph BL [Business Logic Layer]
        D[PDF Processor]
        E[Text Cleaner]
        F[Context Manager]
        G[Scene Analyzer]
        H[Prompt Builder]
        I[Image Generator]
    end
    C <--> BL
    BL <--> J[Data Access Layer]
    J <--> K[(SQLite)]
    J <--> L[File Storage]
    G <--> M[Hosted LLM API]
    I <--> N[Hosted Image Generation API]
```

# Core Data flow
```mermaid
flowchart TD
    A[PDF Upload] --> B[PDF Processor]
    B --> C[Text Cleaner]
    C --> D[Context Manager]
    D --> E[Scene Analyzer]
    E --> F[Prompt Builder]
    F --> G[Image Generator]
    G --> H[Storage]
    H --> I[Reading Interface]
```

# Black Boxes — Module responsibilities
| Module | Input | Output |
|---|---|---|
| PDF Processor | PDF file | Page-wise text |
| Text Cleaner | Raw text | Cleaned text |
| Context Manager | Previous pages | Relevant narrative context |
| Scene Analyzer | Text + context | Structured scene |
| Prompt Builder | Scene + context | Visual prompt |
| Image Generator | Prompt + optional references | Illustration |
| Storage | Data and images | Stored records |
| Backend | API requests | API responses |
| Frontend | API responses | User interface |


# Planned module interfaces
extract_pages(pdf_path)
clean_text(raw_text)
get_context(book_id, page_number)
analyze_scene(text, context)
build_prompt(scene, context)
generate_image(prompt, references=None)
save_illustration(book_id, page_number, image)