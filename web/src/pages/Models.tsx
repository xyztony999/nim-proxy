// ModelsPage — 模型目录治理：目录刷新 / 单模型探测 / 精选集合维护。
// 契约：models-api.md v1.0 §4.2/§7；交互：interaction/owner/models/models.md v1.0。
import {
  Alert, Box, Button, Checkbox, Dialog, DialogActions, DialogContent,
  DialogTitle, MenuItem, Snackbar, Table, TableBody, TableCell, TableContainer, TableHead,
  TableRow, TextField, Tooltip, Typography, type SxProps, type Theme,
} from "@mui/material";
import CheckCircle from "@mui/icons-material/CheckCircle";
import Refresh from "@mui/icons-material/Refresh";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { Link } from "react-router-dom";
import {
  listModels, listUpstreamKeys, probeModel, refreshCatalog, saveSelection,
} from "../api/actions";
import { ApiError } from "../api/client";
import type { CatalogModel, ProbeResult, ProbeStatus } from "../api/types";
import { Loading } from "../components/Feedback";
import { Mono, PageHeader, Panel } from "../components/ui";
import { useApi } from "../hooks/useApi";
import { fmtLocal } from "../lib/format";

const PROBE_STATUS_META: Record<ProbeStatus, { label: string; color: string }> = {
  unprobed: { label: "未探测", color: "text.secondary" },
  available: { label: "可用", color: "success.main" },
  unavailable: { label: "不可用", color: "error.main" },
  probe_error: { label: "探测未决", color: "warning.main" },
};

// Sticky column offsets for the checkbox / index / model cells (see stickyCell).
const STICKY_MODEL_LEFT = 48 + 60;

function ProbeChip({ status, note }: { status: ProbeStatus; note: string | null }) {
  const meta = PROBE_STATUS_META[status];
  const chip = (
    <Box
      sx={{
        display: "inline-flex", alignItems: "center", gap: 0.75, px: 1, py: 0.25,
        borderRadius: 1.5, border: "1px solid", borderColor: "divider", fontSize: 12,
        fontWeight: 500, color: meta.color,
      }}
    >
      <Box sx={{ width: 6, height: 6, borderRadius: "50%", backgroundColor: "currentColor" }} />
      {meta.label}
    </Box>
  );
  return status === "probe_error" && note ? <Tooltip title={note}>{chip}</Tooltip> : chip;
}

function MissingBadge() {
  return (
    <Box
      component="span"
      sx={{
        px: 0.75, py: 0.1, borderRadius: 1, border: "1px solid", borderColor: "divider",
        fontSize: 11, color: "text.secondary", whiteSpace: "nowrap",
      }}
    >
      已从上游消失
    </Box>
  );
}

const stickyCell = (left: number): SxProps<Theme> => ({
  position: "sticky", left, zIndex: 1, backgroundColor: "background.paper",
});
const stickyRightCell: SxProps<Theme> = {
  position: "sticky", right: 0, zIndex: 1, backgroundColor: "background.paper",
};

function KeySelect({
  label, value, width, keys, error, onChange,
}: {
  label: string;
  value: string;
  width: number | string;
  keys: { id: string; label: string; enabled: boolean }[];
  error: string | null;
  onChange: (v: string) => void;
}) {
  return (
    <TextField select size="small" label={label} value={value} onChange={(e) => onChange(e.target.value)} sx={{ width }}>
      <MenuItem value="auto">自动：取一把启用的密钥</MenuItem>
      {keys.filter((k) => k.enabled).map((k) => (
        <MenuItem key={k.id} value={k.id}>{k.label}</MenuItem>
      ))}
      {error && <MenuItem disabled>密钥列表加载失败</MenuItem>}
    </TextField>
  );
}

export default function Models() {
  // filters (probe_status / selected / keyword) — feed listModels via useApi deps
  const [probeStatus, setProbeStatus] = useState("all");
  const [selectedFilter, setSelectedFilter] = useState("all");
  const [keyword, setKeyword] = useState("");
  const [committedKeyword, setCommittedKeyword] = useState("");
  useEffect(() => {
    const t = setTimeout(() => setCommittedKeyword(keyword.trim()), 300);
    return () => clearTimeout(t);
  }, [keyword]);
  const filtersActive = probeStatus !== "all" || selectedFilter !== "all" || committedKeyword !== "";

  const models = useApi(
    () =>
      listModels({
        probe_status: probeStatus === "all" ? undefined : probeStatus,
        selected: selectedFilter === "all" ? undefined : selectedFilter === "true",
        keyword: committedKeyword === "" ? undefined : committedKeyword,
      }),
    [probeStatus, selectedFilter, committedKeyword],
  );
  const keys = useApi(listUpstreamKeys);

  const [selection, setSelection] = useState<Set<string>>(new Set());
  const [overrides, setOverrides] = useState<Record<string, ProbeResult>>({});
  const [probeBusy, setProbeBusy] = useState<Set<string>>(new Set());
  const [saving, setSaving] = useState(false);
  const [refreshOpen, setRefreshOpen] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshKeyId, setRefreshKeyId] = useState("auto");
  const [probeKeyId, setProbeKeyId] = useState("auto");
  const [lastRefreshedAt, setLastRefreshedAt] = useState<string | null>(null);
  const [notice, setNotice] = useState<{ severity: "error" | "warning"; content: ReactNode } | null>(null);
  const [snackbar, setSnackbar] = useState<string | null>(null);

  // Server truth: row checks and probe overrides reset whenever the list is refetched.
  const serverSelected = useMemo(
    () => new Set((models.data ?? []).filter((m) => m.selected).map((m) => m.id)),
    [models.data],
  );
  useEffect(() => {
    setSelection(new Set(serverSelected));
    setOverrides({});
  }, [serverSelected]);

  const rows: CatalogModel[] = useMemo(
    () =>
      (models.data ?? []).map((m) => {
        const o = overrides[m.id];
        if (!o) return m;
        return {
          ...m,
          probe_status: o.probe_status,
          probe_latency_ms: o.probe_latency_ms,
          probed_at: o.probed_at,
          probe_key_id: o.probe_key_id,
          probe_note: o.probe_note,
          probe_key_label: o.probe_key_id
            ? keys.data?.find((k) => k.id === o.probe_key_id)?.label ?? o.probe_key_id
            : null,
        };
      }),
    [models.data, overrides, keys.data],
  );

  const dirty = rows.some((m) => selection.has(m.id) !== m.selected);
  const curatedEmpty = !filtersActive && rows.length > 0 && rows.every((m) => !m.selected);

  const describeError = (e: unknown): ReactNode => (e instanceof Error ? e.message : String(e));

  const toggle = (id: string) =>
    setSelection((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });

  const handleProbe = async (m: CatalogModel) => {
    setProbeBusy((s) => new Set(s).add(m.id));
    try {
      const r = await probeModel(m.id, probeKeyId === "auto" ? undefined : probeKeyId);
      setOverrides((o) => ({ ...o, [r.id]: r }));
    } catch (e) {
      if (e instanceof ApiError && e.code === "model_not_found") {
        setNotice({ severity: "warning", content: <>这个模型已不在目录里。刷新目录后列表会更新。</> });
        models.reload();
      } else {
        setNotice({ severity: "error", content: describeError(e) });
      }
    } finally {
      setProbeBusy((s) => {
        const n = new Set(s);
        n.delete(m.id);
        return n;
      });
    }
  };

  const handleRefresh = async () => {
    setRefreshing(true);
    try {
      const r = await refreshCatalog(refreshKeyId === "auto" ? undefined : refreshKeyId);
      setRefreshOpen(false);
      setLastRefreshedAt(r.refreshed_at);
      setSnackbar(`已对齐：共 ${r.total} 个模型，新增 ${r.added}，标记消失 ${r.marked_missing}`);
      models.reload();
    } catch (e) {
      if (e instanceof ApiError && e.code === "upstream_keys_empty") {
        setNotice({
          severity: "warning",
          content: (
            <>当前没有启用的上游密钥。请先到「<Link to="/upstream-keys">上游密钥</Link>」页启用一把，再回来刷新或探测。</>
          ),
        });
        setRefreshOpen(false);
      } else if (e instanceof ApiError && e.code === "upstream_unavailable") {
        setNotice({ severity: "warning", content: <>上游暂时拉不到目录。稍后再点一次「刷新目录」；你已勾选的精选不受影响。</> });
      } else {
        setNotice({ severity: "error", content: describeError(e) });
      }
    } finally {
      setRefreshing(false);
    }
  };

  const handleSave = async () => {
    setSaving(true);
    try {
      const r = await saveSelection([...selection]);
      setSnackbar(`已保存，客户端将看到 ${r.selected_count} 个精选模型`);
      models.reload();
    } catch (e) {
      if (e instanceof ApiError && e.code === "selection_invalid_model") {
        setNotice({ severity: "warning", content: <>勾选列表里有已失效的模型（可能已从上游消失）。请先「刷新目录」再重新勾选保存。</> });
      } else {
        setNotice({ severity: "error", content: describeError(e) });
      }
    } finally {
      setSaving(false);
    }
  };

  if (models.loading) return <Loading />;
  if (models.error) {
    return (
      <Box>
        <PageHeader title="模型目录" subtitle="管理 NIM 模型目录与客户端精选" />
        <Alert severity="error" action={<Button color="inherit" size="small" onClick={models.reload}>重试</Button>}>
          {models.error}
        </Alert>
      </Box>
    );
  }

  return (
    <Box>
      <PageHeader
        title="模型目录"
        subtitle="勾选要暴露给客户端的模型并保存；/v1/models 只返回精选，精选为空则回退上游全目录"
        action={
          <Box sx={{ display: "flex", gap: 1 }}>
            <Button variant="outlined" startIcon={<Refresh />} onClick={() => setRefreshOpen(true)}>
              刷新目录
            </Button>
            <Button variant="contained" disabled={!dirty || saving} onClick={handleSave}>
              保存精选
            </Button>
          </Box>
        }
      />

      {notice && (
        <Alert severity={notice.severity} sx={{ mb: 2 }} onClose={() => setNotice(null)}>
          {notice.content}
        </Alert>
      )}
      {curatedEmpty && (
        <Alert severity="info" sx={{ mb: 2 }}>
          还没有勾选精选模型，客户端会看到上游全部模型。勾选后点「保存精选」即可只暴露可用模型。
        </Alert>
      )}

      <Box sx={{ display: "flex", gap: 1.5, mb: 2, flexWrap: "wrap", alignItems: "center" }}>
        <TextField select size="small" label="探测状态" value={probeStatus} onChange={(e) => setProbeStatus(e.target.value)} sx={{ width: 150 }}>
          <MenuItem value="all">全部</MenuItem>
          {(Object.keys(PROBE_STATUS_META) as ProbeStatus[]).map((s) => (
            <MenuItem key={s} value={s}>{PROBE_STATUS_META[s].label}</MenuItem>
          ))}
        </TextField>
        <TextField select size="small" label="精选" value={selectedFilter} onChange={(e) => setSelectedFilter(e.target.value)} sx={{ width: 130 }}>
          <MenuItem value="all">全部</MenuItem>
          <MenuItem value="true">已精选</MenuItem>
          <MenuItem value="false">未精选</MenuItem>
        </TextField>
        <TextField
          size="small"
          label="关键字"
          placeholder="模型名包含…"
          value={keyword}
          onChange={(e) => setKeyword(e.target.value)}
          sx={{ width: 220 }}
        />
        <Box sx={{ flexGrow: 1 }} />
        <KeySelect label="探测密钥" value={probeKeyId} width={210} keys={keys.data ?? []} error={keys.error} onChange={setProbeKeyId} />
      </Box>

      <Panel>
        <TableContainer sx={{ overflowX: "auto" }}>
          <Table size="small" sx={{ minWidth: 1240 }}>
            <TableHead>
              <TableRow>
                <TableCell sx={stickyCell(0)} padding="checkbox" />
                <TableCell sx={{ ...stickyCell(48), width: 60 }}>序号</TableCell>
                <TableCell sx={{ ...stickyCell(STICKY_MODEL_LEFT), width: 220 }}>模型</TableCell>
                <TableCell>精选</TableCell>
                <TableCell>探测状态</TableCell>
                <TableCell align="right">探测延迟</TableCell>
                <TableCell sx={{ width: 170 }}>探测时间</TableCell>
                <TableCell>探测密钥</TableCell>
                <TableCell>遥测（7 天）</TableCell>
                <TableCell sx={{ width: 200 }}>最近出现</TableCell>
                <TableCell align="right" sx={stickyRightCell}>操作</TableCell>
              </TableRow>
            </TableHead>
            <TableBody>
              {rows.map((m, i) => {
                const missing =
                  lastRefreshedAt !== null &&
                  new Date(m.last_seen_at).getTime() < new Date(lastRefreshedAt).getTime();
                const probing = probeBusy.has(m.id);
                const t = m.telemetry;
                return (
                  <TableRow key={m.id} hover>
                    <TableCell sx={stickyCell(0)} padding="checkbox">
                      <Checkbox
                        size="small"
                        color="success"
                        checked={selection.has(m.id)}
                        onChange={() => toggle(m.id)}
                        slotProps={{ input: { "aria-label": `精选 ${m.model}` } }}
                      />
                    </TableCell>
                    <TableCell sx={{ ...stickyCell(48), color: "text.secondary" }}>{i + 1}</TableCell>
                    <TableCell sx={stickyCell(STICKY_MODEL_LEFT)}>
                      <Mono sx={{ fontSize: 13 }}>{m.model}</Mono>
                    </TableCell>
                    <TableCell>
                      {selection.has(m.id)
                        ? <CheckCircle fontSize="small" color="success" aria-label="已精选" />
                        : <Typography variant="body2" color="text.secondary">—</Typography>}
                    </TableCell>
                    <TableCell><ProbeChip status={m.probe_status} note={m.probe_note} /></TableCell>
                    <TableCell align="right">
                      <Mono sx={{ fontSize: 13, color: m.probe_status === "available" ? "text.primary" : "text.secondary" }}>
                        {m.probe_status === "available" && m.probe_latency_ms != null ? `${m.probe_latency_ms} ms` : "—"}
                      </Mono>
                    </TableCell>
                    <TableCell>
                      <Typography variant="body2" color="text.secondary">{fmtLocal(m.probed_at)}</Typography>
                    </TableCell>
                    <TableCell>
                      <Typography variant="body2" color={m.probe_key_label ? "text.primary" : "text.secondary"}>
                        {m.probe_key_label ?? "—"}
                      </Typography>
                    </TableCell>
                    <TableCell>
                      {t && t.requests > 0 ? (
                        <Tooltip title={`最近请求 ${fmtLocal(t.last_seen_at)}`}>
                          <Mono sx={{ fontSize: 13 }}>
                            {t.requests} / {t.errors} / {t.last_status ?? "—"}
                          </Mono>
                        </Tooltip>
                      ) : (
                        <Typography variant="body2" color="text.secondary">—</Typography>
                      )}
                    </TableCell>
                    <TableCell>
                      <Box sx={{ display: "flex", alignItems: "center", gap: 1 }}>
                        <Typography variant="body2" color="text.secondary">{fmtLocal(m.last_seen_at)}</Typography>
                        {missing && <MissingBadge />}
                      </Box>
                    </TableCell>
                    <TableCell align="right" sx={stickyRightCell}>
                      <Button size="small" disabled={probing} onClick={() => handleProbe(m)}>
                        {probing ? "探测中…" : "探测"}
                      </Button>
                    </TableCell>
                  </TableRow>
                );
              })}
              {rows.length === 0 && (
                <TableRow>
                  <TableCell colSpan={11} sx={{ textAlign: "center", color: "text.secondary", py: 6 }}>
                    {filtersActive
                      ? "没有符合筛选条件的模型。调整筛选条件，或点「刷新目录」重新对齐。"
                      : "目录还没有拉取过。点右上角「刷新目录」，用一把上游密钥拉取 NIM 模型列表。"}
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </TableContainer>
      </Panel>

      <Dialog open={refreshOpen} onClose={() => !refreshing && setRefreshOpen(false)} maxWidth="xs" fullWidth>
        <DialogTitle>刷新目录</DialogTitle>
        <DialogContent>
          <Typography variant="body2" color="text.secondary" sx={{ mb: 2 }}>
            从 NIM 拉取最新模型目录并与台账对齐；已勾选的精选和探测快照不会改动。
          </Typography>
          {keys.error && <Alert severity="warning" sx={{ mb: 2 }}>密钥列表加载失败：{keys.error}</Alert>}
          <KeySelect
            label="上游密钥"
            value={refreshKeyId}
            width="100%"
            keys={keys.data ?? []}
            error={keys.error}
            onChange={setRefreshKeyId}
          />
        </DialogContent>
        <DialogActions>
          <Button onClick={() => setRefreshOpen(false)} disabled={refreshing}>取消</Button>
          <Button variant="contained" onClick={handleRefresh} disabled={refreshing}>开始刷新</Button>
        </DialogActions>
      </Dialog>

      <Snackbar
        open={snackbar !== null}
        autoHideDuration={4000}
        onClose={() => setSnackbar(null)}
        anchorOrigin={{ vertical: "bottom", horizontal: "center" }}
      >
        <Alert severity="success" variant="outlined" onClose={() => setSnackbar(null)}>{snackbar}</Alert>
      </Snackbar>
    </Box>
  );
}
