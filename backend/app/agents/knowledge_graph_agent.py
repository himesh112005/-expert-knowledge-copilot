"""
KnowledgeGraphAgent — spaCy entity extraction and NetworkX relationship traversal.

Responsibility:
    On ingestion: Runs spaCy NER + rule-based enhancements to build and save a category-specific graph.
    On query: Traverses nodes/edges to answer relationship queries and feeds raw sources to Guardrail.
"""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

import networkx as nx
import spacy
from networkx.readwrite import json_graph

import tempfile
from app.core.llm import call_groq

logger = logging.getLogger(__name__)

GRAPH_DIR = os.path.join(tempfile.gettempdir(), "ek_uploads")
nlp = None


# ── Lazy spaCy Loader ─────────────────────────────────────────────────────────


def _get_nlp() -> Any:
    global nlp
    if nlp is None:
        try:
            logger.info("Loading spaCy model 'en_core_web_sm'...")
            nlp = spacy.load("en_core_web_sm")
        except (OSError, IOError):
            logger.info("Downloading spaCy model 'en_core_web_sm'...")
            from spacy.cli import download

            download("en_core_web_sm")
            nlp = spacy.load("en_core_web_sm")
    return nlp


# ── Entity extraction rules ───────────────────────────────────────────────────


def extract_entities_and_relations(text: str) -> list[dict]:
    """
    Extract Equipment/Part, Failure, and Fix entities from raw text.
    """
    sp = _get_nlp()
    doc = sp(text)

    entities = []

    # 1. Equipment/Part extraction
    # Match model numbers and serial codes: letters + digits and hyphens/letters
    model_pattern = re.compile(r"\b[A-Za-z0-9]+-[A-Za-z0-9]+(?:-[A-Za-z0-9]+)*\b")
    for m in model_pattern.finditer(text):
        entities.append({"name": m.group(0), "type": "Equipment/Part"})

    # Also extract noun chunks matching common equipment terms or title-cased
    for chunk in doc.noun_chunks:
        ct = chunk.text.strip()
        ct_clean = re.sub(r"\s+", " ", ct)
        if any(
            term in ct_clean.lower()
            for term in [
                "turbine",
                "rotor",
                "blade",
                "bearing",
                "compressor",
                "gearbox",
                "pump",
                "valve",
                "engine",
                "motor",
                "shaft",
                "coupling",
            ]
        ):
            entities.append({"name": ct_clean, "type": "Equipment/Part"})

    # 2. Failure extraction
    failure_keywords = [
        "failure",
        "crack",
        "leak",
        "wear",
        "fouling",
        "unbalance",
        "stall",
        "fatigue",
        "clogged",
        "damage",
        "vibration",
        "overheat",
        "overheating",
    ]
    for sent in doc.sents:
        sent_text = sent.text.lower()
        if any(kw in sent_text for kw in failure_keywords):
            found = False
            for chunk in sent.noun_chunks:
                ct = chunk.text.strip()
                if any(kw in ct.lower() for kw in failure_keywords):
                    entities.append({"name": ct, "type": "Failure"})
                    found = True
            if not found:
                entities.append({"name": sent.text.strip(), "type": "Failure"})

    # 3. Fix extraction
    fix_keywords = [
        "repair",
        "replace",
        "replacement",
        "fix",
        "wash",
        "washing",
        "torque",
        "tighten",
        "tightening",
        "inspection",
        "inspect",
        "overhaul",
    ]
    for sent in doc.sents:
        sent_text = sent.text.lower()
        if any(kw in sent_text for kw in fix_keywords):
            found = False
            for chunk in sent.noun_chunks:
                ct = chunk.text.strip()
                if any(kw in ct.lower() for kw in fix_keywords):
                    entities.append({"name": ct, "type": "Fix"})
                    found = True
            if not found:
                entities.append({"name": sent.text.strip(), "type": "Fix"})

    # Deduplicate entities case-insensitively
    unique_entities = {}
    for ent in entities:
        name = ent["name"].strip()
        if not name or len(name) < 2:
            continue
        key = (name.lower(), ent["type"])
        if key not in unique_entities or len(name) > len(unique_entities[key]["name"]):
            unique_entities[key] = {"name": name, "type": ent["type"]}

    return list(unique_entities.values())


# ── Persistence Helpers ───────────────────────────────────────────────────────


def _get_graph_path(category: str) -> str:
    os.makedirs(GRAPH_DIR, exist_ok=True)
    return os.path.join(GRAPH_DIR, f"knowledge_graph_{category}.json")


def load_graph(category: str) -> nx.DiGraph:
    path = _get_graph_path(category)
    if os.path.exists(path):
        try:
            with open(path) as f:
                data = json.load(f)
            return json_graph.node_link_graph(data)
        except Exception as exc:
            logger.warning("Failed to load graph from %s: %s. Creating new graph.", path, exc)
    return nx.DiGraph()


def save_graph(G: nx.DiGraph, category: str):
    path = _get_graph_path(category)
    try:
        data = json_graph.node_link_data(G)
        with open(path, "w") as f:
            json.dump(data, f)
    except Exception as exc:
        logger.error("Failed to save graph to %s: %s", path, exc)


# ── Ingestion Hook ────────────────────────────────────────────────────────────


def update_knowledge_graph_from_chunks(chunks: list[str], category: str):
    """
    Called by ingest_agent after document chunks are extracted.
    Identifies entities and updates the persistent NetworkX graph.
    """
    G = load_graph(category)

    for chunk in chunks:
        entities = extract_entities_and_relations(chunk)
        if not entities:
            continue

        # Add nodes
        for ent in entities:
            node_id = ent["name"].lower()
            if not G.has_node(node_id):
                G.add_node(node_id, name=ent["name"], type=ent["type"])

        # Group entities for relationship wiring
        equipments = [e for e in entities if e["type"] == "Equipment/Part"]
        failures = [e for e in entities if e["type"] == "Failure"]
        fixes = [e for e in entities if e["type"] == "Fix"]

        # Equipment/Part -> Failure
        for eq in equipments:
            for fa in failures:
                u, v = eq["name"].lower(), fa["name"].lower()
                sources = G.get_edge_data(u, v, {}).get("sources", [])
                if chunk not in sources:
                    sources.append(chunk)
                G.add_edge(u, v, relation="has_failure", sources=sources)

        # Failure -> Fix
        for fa in failures:
            for fi in fixes:
                u, v = fa["name"].lower(), fi["name"].lower()
                sources = G.get_edge_data(u, v, {}).get("sources", [])
                if chunk not in sources:
                    sources.append(chunk)
                G.add_edge(u, v, relation="fixed_by", sources=sources)

        # Equipment/Part -> Fix
        for eq in equipments:
            for fi in fixes:
                u, v = eq["name"].lower(), fi["name"].lower()
                sources = G.get_edge_data(u, v, {}).get("sources", [])
                if chunk not in sources:
                    sources.append(chunk)
                G.add_edge(u, v, relation="fixed_by", sources=sources)

    save_graph(G, category)


# ── Query traversal logic ─────────────────────────────────────────────────────

_RELATIONSHIP_SYSTEM = """\
You are an expert industrial maintenance assistant.
Synthesize a clear, direct natural-language answer to the user's question using ONLY the provided relationships from the knowledge graph.

If the relationships do not provide the answer, say "I could not find relationships in the graph for X."
Do not extrapolate beyond the facts given."""

_RELATIONSHIP_USER_TEMPLATE = """\
USER QUERY: {query}

RELATIONSHIPS RETRIEVED FROM GRAPH:
{relations}"""


async def query_relationships(query: str) -> dict:
    """
    Search the query for entities, traverse the graph, and use Groq to compile the response.
    """
    # 1. Discover all existing graph categories
    categories = []
    if os.path.exists(GRAPH_DIR):
        for fn in os.listdir(GRAPH_DIR):
            if fn.startswith("knowledge_graph_") and fn.endswith(".json"):
                cat = fn.replace("knowledge_graph_", "").replace(".json", "")
                categories.append(cat)
    if not categories:
        categories = ["general"]

    # 2. Extract entities from the user query
    query_entities = extract_entities_and_relations(query)
    if not query_entities:
        # Fallback: scan query words
        query_entities = [
            {"name": w, "type": "Equipment/Part"} for w in query.split() if len(w) > 3
        ]

    relations_found = []
    collected_sources = set()

    # 3. Search for each entity node in all graphs
    for cat in categories:
        G = load_graph(cat)
        for q_ent in query_entities:
            q_id = q_ent["name"].lower()
            if G.has_node(q_id):
                node_data = G.nodes[q_id]
                # Find outgoing edges (successors)
                for successor_id in G.successors(q_id):
                    edge_data = G.edges[q_id, successor_id]
                    succ_data = G.nodes[successor_id]
                    rel_type = edge_data.get("relation", "related_to")

                    rel_str = f"- {node_data['name']} ({node_data['type']}) --[{rel_type}]--> {succ_data['name']} ({succ_data['type']})"
                    relations_found.append(rel_str)

                    # Collect raw source chunks
                    for src in edge_data.get("sources", []):
                        collected_sources.add(src)

                # Find incoming edges (predecessors)
                for predecessor_id in G.predecessors(q_id):
                    edge_data = G.edges[predecessor_id, q_id]
                    pred_data = G.nodes[predecessor_id]
                    rel_type = edge_data.get("relation", "related_to")

                    rel_str = f"- {pred_data['name']} ({pred_data['type']}) --[{rel_type}]--> {node_data['name']} ({node_data['type']})"
                    relations_found.append(rel_str)

                    for src in edge_data.get("sources", []):
                        collected_sources.add(src)

    if not relations_found:
        return {
            "answer": f"I could not find relationships in the graph for '{query}'.",
            "retrieved_chunks": [],
            "sources": [],
        }

    # 4. Synthesize response using Groq
    relations_str = "\n".join(set(relations_found))
    user_msg = _RELATIONSHIP_USER_TEMPLATE.format(query=query, relations=relations_str)

    try:
        answer = call_groq(_RELATIONSHIP_SYSTEM, user_msg, max_tokens=1000, temperature=0.0)
    except Exception as exc:
        logger.error("Groq call failed for relationship query: %s", exc)
        answer = f"Failed to call Groq for relationship query: {exc}"

    # 5. Build retrieved_chunks for Guardrail validation
    retrieved_chunks = [
        {
            "text": src_text,
            "filename": "knowledge_graph",
            "page": 1,
            "category": "relationship",
        }
        for src_text in collected_sources
    ]

    sources = [{"filename": "knowledge_graph", "page": 1}] if collected_sources else []

    return {
        "answer": answer,
        "retrieved_chunks": retrieved_chunks,
        "sources": sources,
    }


# ── LangGraph node shim ───────────────────────────────────────────────────────


async def knowledge_graph_node(state: dict) -> dict:
    """
    LangGraph node wrapping relationship queries.
    """
    trace = list(state.get("agent_trace", [])) + ["knowledge_graph_agent"]
    logger.info("KnowledgeGraphAgent executing for: %.80s…", state["query"])

    result = await query_relationships(state["query"])

    return {
        "draft_answer": result["answer"],
        "retrieved_chunks": result["retrieved_chunks"],
        "sources": result["sources"],
        "confidence": 100.0 if result["retrieved_chunks"] else 0.0,
        "agent_trace": trace,
    }
