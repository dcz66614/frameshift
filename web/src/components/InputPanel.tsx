// T010 InputPanel — declaration input + JSON paste (PROJECT_BOOK §8.1–8.2).
// T011 adds the JSON file import (<input type=file>): the file text is
// checked by importEditListText (size, JSON parse, edit-list schema)
// and, when valid, loaded into the textarea unchanged. Import never
// rewrites the document; analysis still happens server-side.
//
// Declarations default to UNKNOWN: the UI never pre-selects a "most
// common" rate or endpoint. The target timeline rate must be chosen
// explicitly by the user. Editing a declaration only rewrites that one
// field of the JSON the user supplied (see applyDeclaration); the frame
// math itself always happens server-side in /api/analyze.
import { useState } from "react";
import type { RatesResponse } from "../api/client";
import {
  applyDeclaration,
  importEditListText,
  parseEditList,
  readDeclaration,
  type DeclarationKey,
} from "../api/format";
import { PRESETS } from "../api/presets";

interface InputPanelProps {
  jsonText: string;
  onJsonTextChange: (text: string) => void;
  rates: RatesResponse | null;
  busy: boolean;
  onAnalyze: () => void;
  onValidate: () => void;
}

const RATE_HINTS = ["UNKNOWN", "24000/1001", "24/1", "25/1", "30000/1001", "60000/1001"];
const MODE_HINTS = ["UNKNOWN", "DF", "NDF"];
const ENDPOINT_HINTS = ["UNKNOWN", "CLOSED", "HALF_OPEN"];

export function InputPanel({
  jsonText,
  onJsonTextChange,
  rates,
  busy,
  onAnalyze,
  onValidate,
}: InputPanelProps) {
  const [importMessage, setImportMessage] = useState("");
  const parsed = parseEditList(jsonText);
  const doc = parsed.ok ? parsed.doc : null;

  const onImportFile = async (file: File | undefined) => {
    if (!file) return;
    try {
      const text = await file.text();
      const result = importEditListText(text, file.name);
      if (result.ok) {
        onJsonTextChange(text);
        setImportMessage(result.message);
      } else {
        setImportMessage(result.error);
      }
    } catch {
      setImportMessage(`导入失败：无法读取文件 ${file.name}。`);
    }
  };

  const rateLabel = (rateId: string): string => {
    if (rateId === "UNKNOWN") return "UNKNOWN（未知，枚举全部合法速率）";
    const profile = rates?.rates.find((r) => r.rate_id === rateId);
    return profile
      ? `${profile.display_name}（${profile.picture_rate}）`
      : rateId;
  };

  const changeDeclaration = (key: DeclarationKey, value: string) => {
    if (!parsed.ok) return;
    onJsonTextChange(
      JSON.stringify(applyDeclaration(parsed.doc, key, value), null, 2),
    );
  };

  const declarationValue = (key: DeclarationKey): string =>
    readDeclaration(doc, key) ?? "";

  const targetRates = rates?.rates.map((r) => r.rate_id) ?? [
    "24000/1001",
    "24/1",
    "25/1",
    "30000/1001",
    "60000/1001",
  ];

  return (
    <section aria-labelledby="input-heading" className="panel input-panel">
      <h2 id="input-heading">1 · 输入 / 声明</h2>
      <p className="hint">
        默认声明均为 UNKNOWN：FrameShift 不猜帧率、不猜制式、不猜端点。目标时间线帧率必须由你显式指定，否则不显示目标时间线帧坐标。
      </p>

      <fieldset>
        <legend>预设场景（合成数据，无真实视频）</legend>
        <div className="preset-list" role="group" aria-label="预设场景">
          {PRESETS.map((preset) => (
            <button
              key={preset.id}
              type="button"
              data-testid={`preset-${preset.id}`}
              title={preset.description}
              onClick={() => onJsonTextChange(preset.json)}
            >
              {preset.label}
            </button>
          ))}
        </div>
        <p className="hint" id="preset-hint">
          点击预设载入其 JSON，再按「分析」即可查看结果。
        </p>
      </fieldset>

      <fieldset>
        <legend>声明（与下方 JSON 同步）</legend>
        <div className="declaration-grid">
          <label>
            源帧率提示 source_rate_hint
            <select
              data-testid="decl-source-rate"
              value={declarationValue("source_rate_hint")}
              disabled={!parsed.ok}
              onChange={(e) =>
                changeDeclaration("source_rate_hint", e.target.value)
              }
            >
              {RATE_HINTS.map((r) => (
                <option key={r} value={r}>
                  {rateLabel(r)}
                </option>
              ))}
            </select>
          </label>
          <label>
            时间码制式提示 timecode_mode_hint
            <select
              data-testid="decl-mode"
              value={declarationValue("timecode_mode_hint")}
              disabled={!parsed.ok}
              onChange={(e) =>
                changeDeclaration("timecode_mode_hint", e.target.value)
              }
            >
              {MODE_HINTS.map((m) => (
                <option key={m} value={m}>
                  {m === "UNKNOWN" ? "UNKNOWN（未知，枚举合法 DF / NDF）" : m}
                </option>
              ))}
            </select>
          </label>
          <label>
            区间端点约定 interval_convention_hint
            <select
              data-testid="decl-endpoint"
              value={declarationValue("interval_convention_hint")}
              disabled={!parsed.ok}
              onChange={(e) =>
                changeDeclaration("interval_convention_hint", e.target.value)
              }
            >
              {ENDPOINT_HINTS.map((c) => (
                <option key={c} value={c}>
                  {c === "UNKNOWN"
                    ? "UNKNOWN（未知，枚举 CLOSED / HALF_OPEN）"
                    : c === "CLOSED"
                      ? "CLOSED（闭区间，出点为最后一帧）"
                      : "HALF_OPEN（半开区间，出点为第一帧之外）"}
                </option>
              ))}
            </select>
          </label>
          <label>
            目标时间线帧率 target_timeline_rate（必填）
            <select
              data-testid="decl-target-rate"
              value={declarationValue("target_timeline_rate")}
              disabled={!parsed.ok}
              onChange={(e) =>
                changeDeclaration("target_timeline_rate", e.target.value)
              }
            >
              {targetRates.map((r) => (
                <option key={r} value={r}>
                  {rateLabel(r)}
                </option>
              ))}
            </select>
          </label>
        </div>
        <p className="hint">
          59.94 按 SMPTE ST 12-1 frame-pair 模式：一个时间码标签对应两个画面帧，名义标签率
          30 pair/s。00–59 逐画面帧标签不在支持范围内。
        </p>
      </fieldset>

      <label htmlFor="edit-list-json">
        剪辑清单 JSON（frameshift.edit-list/v1；不读取视频文件）
      </label>
      <textarea
        id="edit-list-json"
        data-testid="edit-list-json"
        value={jsonText}
        onChange={(e) => onJsonTextChange(e.target.value)}
        onKeyDown={(e) => {
          if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
            e.preventDefault();
            onAnalyze();
          }
        }}
        rows={18}
        spellCheck={false}
        aria-describedby="json-hint"
      />
      <p className="hint" id="json-hint">
        快捷键：Ctrl+Enter（macOS 上 Cmd+Enter）直接分析。
        {!parsed.ok && (
          <span className="error-text" role="alert">
            {" "}
            {parsed.error}
          </span>
        )}
      </p>

      <fieldset>
        <legend>导入 JSON 文件（T011）</legend>
        <input
          type="file"
          accept=".json,application/json"
          data-testid="import-file-input"
          onChange={(e) => {
            void onImportFile(e.target.files?.[0]);
            // Reset so the same file can be chosen again.
            e.target.value = "";
          }}
        />
        <p className="hint">
          只导入 frameshift.edit-list/v1 剪辑清单 JSON（不超过 1
          MiB）；不读取视频文件，不支持 EDL / OTIO / FCPXML。
        </p>
        {importMessage && (
          <p role="status" data-testid="import-message">
            {importMessage}
          </p>
        )}
      </fieldset>

      <div className="button-row">
        <button
          type="button"
          data-testid="analyze-button"
          onClick={onAnalyze}
          disabled={busy || !parsed.ok}
        >
          {busy ? "分析中…" : "分析"}
        </button>
        <button
          type="button"
          data-testid="validate-button"
          onClick={onValidate}
          disabled={busy || !parsed.ok}
        >
          仅校验
        </button>
      </div>
    </section>
  );
}
