import { useNavigate } from 'react-router-dom'
import Hero3D from '../components/Hero3D'
import Icon from '../components/icons'
import { Disclaimer } from '../components/UI'
import s from './Home.module.css'

const FEATURES = [
  { to: '/symptoms',  tone: 'info', icon: 'symptoms', title: 'Symptom Checker',       desc: 'Describe how you feel and see medicines commonly used for it.' },
  { to: '/scan',      tone: 'acc',  icon: 'scan',     title: 'Scan Expiry',           desc: 'Photograph a strip to read its name and expiry date.' },
  { to: '/check',     tone: 'ok',   icon: 'safety',   title: 'Safety Check',          desc: 'Check a medicine for your age and with what else you take.' },
  { to: '/medicines', tone: 'pri',  icon: 'book',     title: 'Medicine Encyclopedia', desc: 'Look up uses, side effects and brand names.' },
]

const STEPS = [
  { title: 'Photograph or describe', desc: 'Snap the strip, or type how you feel.' },
  { title: 'We read and match',      desc: 'MedScan reads the label and checks our medicine database.' },
  { title: 'Decide with care',       desc: 'See expiry, uses and safety notes. Ask a pharmacist if unsure.' },
]

const reduced = () => window.matchMedia?.('(prefers-reduced-motion: reduce)').matches

// Cards lean slightly toward the pointer
function tiltMove(e) {
  if (reduced()) return
  const el = e.currentTarget
  const r = el.getBoundingClientRect()
  const x = (e.clientX - r.left) / r.width - 0.5
  const y = (e.clientY - r.top) / r.height - 0.5
  el.style.transform = `perspective(800px) rotateX(${(-y * 6).toFixed(2)}deg) rotateY(${(x * 7).toFixed(2)}deg) translateY(-3px)`
  el.style.boxShadow = 'var(--sh-2)'
}
function tiltLeave(e) {
  e.currentTarget.style.transform = ''
  e.currentTarget.style.boxShadow = ''
}

export default function Home() {
  const navigate = useNavigate()
  // The 3D strip is the Dolo 650 sample: open Scan with it loaded, ready to read
  const tryExample = () => navigate('/scan', { state: { sample: 'dolo' } })

  return (
    <div className={s.page}>
      <section className={s.hero}>
        <div className={s.heroText}>
          <span className={s.kicker}><span className={s.kickerDot} />For medicines already at home</span>
          <h2 className={s.headline}>Know your medicine before you take it.</h2>
          <p className={s.lede}>
            Read a strip's name and expiry, check it's safe with what else you take, and look up what
            it's for. In plain language.
          </p>
          <div className={s.ctas}>
            <button type="button" className="btn btn-primary btn-lg" onClick={() => navigate('/scan')}>
              <Icon name="scan" size={18} stroke={2} />Scan a strip
            </button>
            <button type="button" className={`btn btn-lg ${s.ctaSecondary}`} onClick={() => navigate('/symptoms')}>
              Check symptoms
            </button>
          </div>
        </div>
        <div className={s.heroArt} onClick={tryExample} title="Try scanning this strip">
          <div className={s.artStage}><Hero3D /></div>
          <button type="button" className={s.floatCard} onClick={e => { e.stopPropagation(); tryExample() }}>
            <span className={s.floatTop}>
              <span className={s.floatTag}>Example</span>
              <span className="status" data-tone="ok">Valid</span>
            </span>
            <span className={s.floatTitle}>Dolo 650</span>
            <span className={s.floatSub}>Paracetamol 650 mg · Expires Mar 2028</span>
            <span className={s.floatCta}>Try scanning this strip<Icon name="arrow" size={14} stroke={2.4} /></span>
          </button>
        </div>
      </section>

      <section className={s.section}>
        <h3 className={s.h3}>What MedScan can do</h3>
        <div className={s.features}>
          {FEATURES.map(f => (
            <button key={f.to} type="button" className={s.feature}
                    onMouseMove={tiltMove} onMouseLeave={tiltLeave} onClick={() => navigate(f.to)}>
              <span className={`icon-tile tone-${f.tone}`}><Icon name={f.icon} size={22} /></span>
              <span className={s.featureTitle}>{f.title}</span>
              <span className={s.featureDesc}>{f.desc}</span>
            </button>
          ))}
        </div>
      </section>

      <section className={`card ${s.how}`}>
        <h3 className={s.h3}>How it works</h3>
        <ol className={s.steps}>
          {STEPS.map((st, i) => (
            <li key={st.title} className={s.step}>
              <span className={s.stepNum}>{i + 1}</span>
              <div>
                <div className={s.stepTitle}>{st.title}</div>
                <div className={s.stepDesc}>{st.desc}</div>
              </div>
            </li>
          ))}
        </ol>
      </section>

      <Disclaimer />
    </div>
  )
}