import { useNavigate } from 'react-router-dom'
import { useLang, useT } from '../i18n'
import Icon from './Icon'
import { useEscape } from './ui'

const GUIDE_GROUPS = [
  {
    title: 'Before Queuing & Goal Setting',
    title_zh: '開排前準備與進步追蹤',
    items: [
      {
        en: '10-second Pre-Queue Map Cheat Sheet',
        zh: '選圖開排前 10 秒作戰小抄（保持套路 / 避免地雷 / 搭檔）',
        where: 'Maps & Tactics → Cheat Sheet',
        where_zh: '地圖與戰術 → 開排前作戰小抄',
        path: '/?view=tactics&sub=cheat',
      },
      {
        en: 'Highest-ROI Leaks & Active 5-Match Mission + 10m Warmup',
        zh: '找出掉最多回合的個人根因、鎖定 5 場任務與動態 10 分鐘熱身',
        where: 'Coach Hub',
        where_zh: '個人教練（預設首頁）',
        path: '/?view=coach',
      },
      {
        en: 'Film Room 8s Loop Preview + Gold-Standard Own Contrast',
        zh: '教練頁直接循環預覽 8 秒失誤片段 vs 你自己的滿分打法範本',
        where: 'Coach Hub → Expand Leak → 8s Preview',
        where_zh: '個人教練 → 展開任一掉分項 → 8 秒循環預覽',
        path: '/?view=coach',
      },
    ],
  },
  {
    title: 'Ratings, Aim & Utility Mechanics',
    title_zh: '多維評分、準星彈道與道具細節',
    items: [
      {
        en: 'HLTV 3.0 / Leetify / RWS + Compare Radar vs Rank Tier or Friends',
        zh: 'HLTV 3.0 / Leetify / RWS 評分＋雷達圖跟指定隊友或段位基準 PK',
        where: 'Ratings & Economy → Ratings & Radar',
        where_zh: '評分與經濟 → 多維評分雷達',
        path: '/?view=rating&sub=ratings',
      },
      {
        en: 'Per-Weapon Spray Recoil Drift Curve (Bullets 1–10)',
        zh: 'AK / M4 前 10 發彈道偏移曲線（看清第 4–8 發偏高／偏右）',
        where: 'Mechanics → Aim & Movement → Recoil Drift',
        where_zh: '槍法與對槍 → 準星與急停 → 分武器壓槍曲線',
        path: '/?view=mech&sub=aim&open=recoil',
      },
      {
        en: 'Grenade Lineup Atlas (Throw → Landing Arrows)',
        zh: '互動道具拋物線圖譜（投擲點 → 落點箭頭與好閃／廢道具）',
        where: 'Maps & Tactics → Utility → Lineup Atlas',
        where_zh: '地圖與戰術 → 道具成效 → 道具拋物線圖譜',
        path: '/?view=tactics&sub=util&open=atlas',
      },
    ],
  },
  {
    title: 'Economy, Clutches, Replay & Export',
    title_zh: '經濟、殘局拆解、2D 復盤與匯出',
    items: [
      {
        en: '1vX Clutch Conversion (1v1 / 1v2 / Post-Plant vs Retake)',
        zh: '1v1 / 1v2 / 1v3+ 殘局轉換率與下包後守包 vs CT 回防拆解',
        where: 'Ratings & Economy → Economy & WPA → Clutches',
        where_zh: '評分與經濟 → 經濟與關鍵擊殺 → 殘局拆解',
        path: '/?view=rating&sub=eco&open=clutch',
      },
      {
        en: 'Match Economy Curve, Bad Forces & Unused Utility on Death',
        zh: '單場每回合隊伍經濟走勢、亂強起標記與陣亡未丟道具價值',
        where: 'Matches → Pick Match → Economy & Utility Curve',
        where_zh: '比賽 → 選任一場比賽 → 隊伍經濟走勢與陣亡未丟道具',
        path: '/matches',
      },
      {
        en: '2D Replay Audio Rings & Multi-Level Nuke Radar',
        zh: '2D 復盤跑步腳步聲圓圈與 Nuke 上下層切換（Z 軸自動區分）',
        where: 'Matches → Replay Tab',
        where_zh: '比賽 → 2D 復盤頁籤',
        path: '/matches',
      },
    ],
  },
]

export default function FeatureGuide({ open, onClose }) {
  const t = useT(), lang = useLang(), zh = lang === 'zh', nav = useNavigate()
  useEscape(onClose, open)
  if (!open) return null

  return (
    <div className="drawer-back" onClick={onClose}>
      <div className="drawer" style={{ width: 'min(520px, 95vw)' }} onClick={(e) => e.stopPropagation()}>
        <div className="row between" style={{ marginBottom: 8 }}>
          <h3 style={{ margin: 0 }}><Icon name="target-arrows" color="var(--accent)" />{t('Feature Guide & Navigation')}</h3>
          <button className="btn small" onClick={onClose}>✕</button>
        </div>
        <div className="muted" style={{ fontSize: '.82rem', marginBottom: 14, lineHeight: 1.5 }}>
          {t('guide_intro')}
        </div>

        <div style={{ display: 'grid', gap: 14 }}>
          {GUIDE_GROUPS.map((grp, gi) => (
            <div key={gi} className="card" style={{ padding: 14 }}>
              <div style={{ fontSize: '.78rem', fontWeight: 800, color: 'var(--accent2)', marginBottom: 10 }}>
                {zh ? grp.title_zh : grp.title}
              </div>
              <div style={{ display: 'grid', gap: 8 }}>
                {grp.items.map((it, ii) => (
                  <button key={ii} className="guide-item" onClick={() => { nav(it.path); onClose() }}>
                    <div style={{ textAlign: 'left', flex: 1 }}>
                      <div style={{ fontWeight: 700, fontSize: '.86rem' }}>{zh ? it.zh : it.en}</div>
                      <div className="muted" style={{ fontSize: '.74rem', marginTop: 2 }}>{zh ? it.where_zh : it.where}</div>
                    </div>
                    <span className="chip" style={{ color: 'var(--accent2)' }}>{t('Go')} →</span>
                  </button>
                ))}
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
