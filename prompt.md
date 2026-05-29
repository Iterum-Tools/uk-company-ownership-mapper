Act as an expert Python software engineer. I want to build a lightweight, production-ready corporate intelligence CLI application that maps out multi-tiered UK company ownership structures using the Companies House API and visualizes them using NetworkX and Matplotlib.

### Core Requirements

1. **Authentication & Setup:**
   * Use the official Companies House API base URL: `https://api.company-information.service.gov.uk`.
   * Implement HTTP Basic Authentication cleanly using the `requests` library. The API key must be passed as the username, with a blank password. 
   * Fetch the API key safely from an environment variable (`COMPANIES_HOUSE_API_KEY`) or gracefully fall back to prompting the user for it if missing.

2. **Recursive Structure Crawling (Deep Mapping):**
   * **Search Phase:** Take a text string query from the user, search the `/search/companies` endpoint, and select the top match to get the starting `company_number` and `title`.
   * **Fetch Phase (Recursive):** Build a recursive function to fetch Officers (`/company/{id}/officers`) and PSCs (`/company/{id}/persons-with-significant-control`).
   * **Deep Traversal:** When parsing the PSC data, look for corporate entities (where `person_with_significant_control_kind` indicates a corporate body or legal entity). If a corporate PSC contains a `identification.registration_number` or corporate company number, the script must automatically queue or recursively crawl *that* company number as well. Maintain a `visited_companies` set to prevent infinite loops.

3. **Graph Construction & Visual Presentation (NetworkX + Matplotlib):**
   * Construct a Directed Graph (`nx.DiGraph`).
   * **Nodes:** Differentiate node types using distinct colors and properties:
     * *Target/Core Companies:* Deep Blue (`#1f77b4`)
     * *Intermediate Corporate Owners/Holding Cos:* Light Blue/Cyan (`#17becf`)
     * *Individual Officers/Directors:* Green (`#2ca02c`)
     * *Individual Beneficial Owners (PSCs):* Red (`#d62728`)
   * **Edges:** Draw directional arrows showing relationships. Edges should be labeled clearly (e.g., "Manages" for directors, "Controls [Nature of Control]" for PSCs).
   * **Layout:** Use an appropriate network layout (like `nx.spring_layout` or `nx.kamada_kawai_layout`) with sufficient node spacing (`k` parameter) so that multi-tiered structures are highly readable and labels do not overlap aggressively.

4. **Robust Data Parsing:**
   * Filter out resigned officers (check for the absence of `resigned_on`).
   * Handle edge cases where names are broken into `name_elements` instead of a raw `name` string.
   * Clean up "nature of control" slug strings (e.g., convert `ownership-of-shares-50-to-75-percent` to a clean title like `Ownership Of Shares 50 To 75 Percent`).

Please write a clean, well-documented, modular Python script that implements this complete architecture. Ensure it is robust enough to run immediately once the API key is provided.