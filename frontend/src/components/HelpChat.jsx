import { useEffect, useRef, useState } from 'react'
import { apiRequest } from '../api'
import { matchQuestion, pickupAnswer, summarize, topics } from './chatRules'
import './HelpChat.css'

export default function HelpChat({ role, token, onNavigate }) {
  const dialog = useRef(null)
  const log = useRef(null)
  const [history, setHistory] = useState([])
  const [loading, setLoading] = useState(false)

  useEffect(() => {
    log.current.scrollTop = log.current.scrollHeight
  }, [history, loading])

  async function ask(question, topic = matchQuestion(role, question)) {
    if (!question || loading) return
    let answer = topic?.answer ?? 'I couldn’t match that question. Try one of the suggested topics above.'
    if (topic?.path) {
      setLoading(true)
      try {
        const rows = await apiRequest(topic.path, { token })
        answer = topic.path === '/donations/my/allocations'
          ? pickupAnswer(rows)
          : answer + ' ' + summarize(rows)
      } catch {
        answer = 'I couldn’t load your records. Try again or check the linked page.'
      } finally {
        setLoading(false)
      }
    }
    setHistory(previous => [...previous.slice(-19), { question, answer, topic }])
  }

  return <>
    <button className="help-launch" onClick={() => dialog.current.showModal()}>Help chat</button>
    <dialog className="help-chat" ref={dialog} aria-label="Foodys help">
      <header>
        <strong>Foodys · {role === 'ngo' ? 'NGO' : 'Donor'} help</strong>
        <button onClick={() => dialog.current.close()}>Close</button>
      </header>
      <div ref={log} className="help-log">
        <p>Choose a question or type your own.</p>
        {topics[role].map(topic => (
          <button key={topic.label} disabled={loading}
            onClick={() => ask(topic.label, topic)}>{topic.label}</button>
        ))}
        <div role="log">
          {history.map(({ question, answer, topic }, index) => (
            <div key={index}>
              <p className="help-question">{question}</p>
              <p>{answer}</p>
              {topic?.page && <button onClick={() => {
                dialog.current.close()
                onNavigate(topic.page)
              }}>Open {topic.destination} →</button>}
            </div>
          ))}
          {loading && <p>Checking your records…</p>}
        </div>
      </div>
      <form onSubmit={event => {
        event.preventDefault()
        ask(event.currentTarget.elements.question.value.trim())
        event.currentTarget.reset()
      }}>
        <input name="question" aria-label="Ask about Foodys" placeholder="Ask about Foodys…" maxLength={300} required />
        <button disabled={loading}>Send</button>
      </form>
    </dialog>
  </>
}
