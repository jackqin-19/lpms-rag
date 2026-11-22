import { useEffect, useRef, useState } from "react";
import { api, patchApi, readTurnStream } from "../lib/api";

const activeStatuses = ["queued", "running", "cancelling"];
export default function useChat(ready) {
  const [conversations, setConversations] = useState([]);
  const [current, setCurrent] = useState(null);
  const [turns, setTurns] = useState([]);
  const [loading, setLoading] = useState(false);
  const [initialized, setInitialized] = useState(false);
  const [sending, setSending] = useState(false);
  const [error, setError] = useState("");
  const [archived, setArchived] = useState(false);
  const [trash, setTrash] = useState(false);
  const [selectedTurn, setSelectedTurn] = useState("");
  const [citation, setCitation] = useState("");
  const [drafts, setDrafts] = useState({});
  const [pendingDraftKey, setPendingDraftKey] = useState("");
  const draftKey = current?.id || pendingDraftKey;
  const channel = useRef(null);
  const sequence = useRef(0);
  const currentId = useRef("");
  const runId = useRef("");
  const stopRequested = useRef(false);

  const refresh = async (showArchived = archived, showTrash = trash) => {
    const rows = await api(
      "conversations" +
        (showTrash ? "?deleted=1" : showArchived ? "?archived=1" : ""),
    );
    setConversations(rows);
    return rows;
  };
  const updateTurn = (id, change) =>
    setTurns((rows) =>
      rows.map((row) =>
        row.id === id
          ? { ...row, ...(typeof change === "function" ? change(row) : change) }
          : row,
      ),
    );
  const connect = async (row, ticket) => {
    channel.current?.abort();
    const controller = new AbortController();
    channel.current = controller;
    runId.current = row.id;
    updateTurn(row.id, { answer: "", phase: "waiting" });
    let terminal = false;
    try {
      await readTurnStream(row.id, controller.signal, (kind, data) => {
        if (sequence.current !== ticket) return;
        if (kind === "delta")
          updateTurn(row.id, (old) => ({
            answer: old.answer + data.text,
            status: "running",
          }));
        if (kind === "phase")
          updateTurn(row.id, {
            phase: data.phase,
            ...(data.evidence ? { draftEvidence: data.evidence } : {}),
          });
        if (kind === "result") {
          terminal = true;
          runId.current = "";
          updateTurn(row.id, {
            answer: data.answer,
            result: data,
            status: "completed",
            phase: "completed",
          });
          refresh().catch(() => {});
        }
        if (kind === "cancelled" || kind === "error") {
          terminal = true;
          runId.current = "";
          updateTurn(row.id, (old) => ({
            answer: data.answer ?? old.answer,
            status: kind === "cancelled" ? "cancelled" : "failed",
            error: data.message || "已停止；未完成内容仅供查看。",
          }));
          refresh().catch(() => {});
        }
      });
      if (!terminal && sequence.current === ticket) {
        const saved = await api("turns/" + row.id);
        updateTurn(row.id, saved);
        if (activeStatuses.includes(saved.status))
          setError("回答连接中断，后台仍在处理。重新打开此对话可继续查看。");
      }
    } catch (e) {
      if (e.name !== "AbortError" && sequence.current === ticket) {
        setError(e.message);
        const saved = await api("turns/" + row.id).catch(() => null);
        if (saved) updateTurn(row.id, saved);
      }
    }
  };
  const open = async (id) => {
    const ticket = ++sequence.current;
    channel.current?.abort();
    setLoading(true);
    setError("");
    setCitation("");
    runId.current = "";
    stopRequested.current = false;
    try {
      const data = await api("conversations/" + id);
      if (sequence.current !== ticket) return;
      currentId.current = id;
      setCurrent(data);
      setTurns(data.turns);
      localStorage.setItem("zhiju.currentConversation", id);
      const last = data.turns.at(-1);
      setSelectedTurn(last?.id || "");
      if (last && activeStatuses.includes(last.status)) connect(last, ticket);
    } catch (e) {
      if (sequence.current === ticket) setError(e.message);
    } finally {
      if (sequence.current === ticket) setLoading(false);
    }
  };
  const fresh = (initialDraft) => {
    const key = initialDraft?.documentScope ? "document:" + initialDraft.documentScope.id : "";
    setPendingDraftKey(key);
    if (initialDraft) setDrafts((saved) => ({
      ...saved, [key]: { ...saved[key], ...initialDraft, useKnowledge: true },
    }));
    ++sequence.current;
    channel.current?.abort();
    currentId.current = "";
    runId.current = "";
    setCurrent(null);
    setTurns([]);
    setSelectedTurn("");
    setCitation("");
    setError("");
    setLoading(false);
    localStorage.removeItem("zhiju.currentConversation");
  };
  useEffect(() => {
    if (!ready) return;
    let live = true;
    setLoading(true);
    refresh(false)
      .then(async (rows) => {
        if (!live) return;
        const stored = localStorage.getItem("zhiju.currentConversation");
        if (stored && rows.some((row) => row.id === stored)) await open(stored);
      })
      .catch((e) => {
        if (live) setError(e.message);
      })
      .finally(() => {
        if (live) {
          setInitialized(true);
          setLoading(false);
        }
      });
    return () => {
      live = false;
      channel.current?.abort();
    };
    // Initialize once after the same-origin cookie and CSRF token are ready.
  }, [ready]);
  const send = async (question, options = {}) => {
    if (
      !ready ||
      !initialized ||
      !question.trim() ||
      sending ||
      loading ||
      runId.current
    )
      return;
    const ticket = sequence.current;
    setSending(true);
    stopRequested.current = false;
    setError("");
    try {
      let id = currentId.current;
      if (!id) {
        const row = await api("conversations", {});
        if (sequence.current !== ticket) return false;
        id = row.id;
        setDrafts((saved) => {
          const { [draftKey]: pending, ...others } = saved;
          return pending ? { ...others, [id]: pending } : saved;
        });
        currentId.current = id;
        setCurrent(row);
        localStorage.setItem("zhiju.currentConversation", id);
      }
      const created = await api("conversations/" + id + "/turns", {
        question,
        ...options,
      });
      if (sequence.current !== ticket) return false;
      setDrafts((saved) => {
        const next = { ...saved };
        delete next[id];
        return next;
      });
      const row = {
        // The server derives the first title from this same current question.
        ...created,
        question,
        answer: "",
        result: {},
        status: "queued",
        phase: "waiting",
        use_knowledge: options.use_knowledge !== false,
        generate: options.generate !== false,
        knowledge_filters: options.knowledge_filters || {},
      };
      setTurns((rows) => [...rows, row]);
      setCurrent((previous) =>
        previous?.title === "新对话"
          ? { ...previous, title: question.slice(0, 60) }
          : previous,
      );
      setSelectedTurn(row.id);
      setCitation("");
      await refresh();
      connect(row, ticket);
      if (stopRequested.current) await stop();
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    } finally {
      setSending(false);
    }
  };
  const stop = async () => {
    stopRequested.current = true;
    const id = runId.current;
    if (!id) return;
    updateTurn(id, { status: "cancelling" });
    try {
      await api("turns/" + id + "/cancel", {});
    } catch (e) {
      setError(e.message);
    }
  };
  const edit = async (id, changes) => {
    try {
      const updated = await patchApi("conversations/" + id, changes);
      await refresh();
      if (currentId.current === id) {
        if (changes.archived) fresh();
        else setCurrent((row) => ({ ...row, ...updated }));
      }
      return true;
    } catch (e) {
      setError(e.message);
      return false;
    }
  };
  const remove = async (id) => {
    await patchApi("conversations/" + id, undefined, "DELETE");
    setDrafts((saved) => {
      const next = { ...saved };
      delete next[id];
      return next;
    });
    if (currentId.current === id) fresh();
    await refresh();
  };
  const showArchive = async (value) => {
    setArchived(value);
    setTrash(false);
    try {
      await refresh(value, false);
    } catch (e) {
      setError(e.message);
    }
  };
  const showTrash = async (value) => {
    setTrash(value);
    setArchived(false);
    try {
      await refresh(false, value);
    } catch (e) {
      setError(e.message);
    }
  };
  const selected = turns.find((row) => row.id === selectedTurn) || turns.at(-1);
  return {
    ready: ready && initialized,
    conversations,
    current,
    draft: drafts[draftKey] || {},
    updateDraft: (changes) => {
      setDrafts((saved) => ({ ...saved, [draftKey]: { ...saved[draftKey], ...changes } }));
    },
    turns,
    selected,
    loading,
    error,
    setError,
    sending,
    archived,
    trash,
    showArchive,
    showTrash,
    open,
    fresh,
    send,
    stop,
    edit,
    remove,
    busy: sending || turns.some((row) => activeStatuses.includes(row.status)),
    select: (id, ref = "") => {
      setSelectedTurn(id);
      setCitation(ref);
    },
    citation,
  };
}
