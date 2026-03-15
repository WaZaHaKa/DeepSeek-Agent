(function () {
  const h = React.createElement;
  const { useMemo, useState } = React;

  function uid(prefix) {
    return prefix + '-' + Math.random().toString(36).slice(2, 10);
  }

  function eventLabel(kind) {
    return String(kind || '').replace(/_/g, ' ');
  }

  async function postJson(path, payload) {
    const response = await fetch(path, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    const data = await response.json().catch(function () {
      return {};
    });
    if (!response.ok) {
      throw new Error(data.error || 'Request failed.');
    }
    return data;
  }

  function resultSummary(result) {
    if (result.final_text) {
      return result.final_text;
    }
    if (result.status === 'awaiting_approval' && result.pending_approval) {
      return 'Paused before running ' + result.pending_approval.tool_name + '.';
    }
    const events = Array.isArray(result.events) ? result.events : [];
    const lastEvent = events.length ? events[events.length - 1] : null;
    return lastEvent ? lastEvent.message : 'Turn completed.';
  }

  function messageFromResult(result) {
    const events = (result.events || []).filter(function (event) {
      return event.kind !== 'final';
    });
    return {
      id: uid('assistant'),
      role: 'assistant',
      content: resultSummary(result),
      activity: events,
      status: result.status,
      timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
    };
  }

  function mergeMessageResult(message, result) {
    const nextActivity = (message.activity || []).concat((result.events || []).filter(function (event) {
      return event.kind !== 'final';
    }));
    const nextSummary = resultSummary(result);
    const combinedContent = nextSummary && message.content && message.content !== nextSummary
      ? message.content + '\n\n' + nextSummary
      : (nextSummary || message.content);
    return Object.assign({}, message, {
      content: combinedContent,
      activity: nextActivity,
      status: result.status,
    });
  }

  function App() {
    const [settings, setSettings] = useState({
      apiKey: '',
      model: 'deepseek-chat',
      profile: 'agent',
      approvalMode: 'balanced',
      planMode: false,
      temperature: 0.7,
      maxTokens: 4096,
      workspaceRoot: '',
      repoSource: '',
      repoBranch: '',
      promptOverride: '',
    });
    const [draft, setDraft] = useState('Inspect the repo and help me make a safe change.');
    const [messages, setMessages] = useState([]);
    const [checkpoint, setCheckpoint] = useState(null);
    const [pendingApproval, setPendingApproval] = useState(null);
    const [connectedRepo, setConnectedRepo] = useState(null);
    const [notice, setNotice] = useState('Point the app at a local repo or paste a GitHub URL to clone into the managed workspace.');
    const [error, setError] = useState('');
    const [isSending, setIsSending] = useState(false);
    const [isConnectingRepo, setIsConnectingRepo] = useState(false);

    const chatDisabled = isSending || Boolean(pendingApproval);
    const repoStatusLine = useMemo(function () {
      if (!connectedRepo) {
        return null;
      }
      return connectedRepo.status || 'Repository connected.';
    }, [connectedRepo]);

    function updateSetting(key, value) {
      setSettings(function (current) {
        return Object.assign({}, current, { [key]: value });
      });
    }

    async function handleConnectRepository() {
      if (!settings.repoSource.trim()) {
        setError('Enter a local repository path or a GitHub repository URL first.');
        return;
      }
      setIsConnectingRepo(true);
      setError('');
      try {
        const data = await postJson('/api/repositories/connect', {
          source: settings.repoSource,
          branch: settings.repoBranch,
        });
        const repository = data.repository;
        setConnectedRepo(repository);
        setMessages([]);
        setCheckpoint(null);
        setPendingApproval(null);
        setSettings(function (current) {
          return Object.assign({}, current, {
            workspaceRoot: repository.workspace_root,
          });
        });
        setNotice(
          (repository.cloned ? 'Cloned ' : 'Opened ') + repository.repo_name +
            ' at ' + repository.workspace_root + '.'
        );
      } catch (err) {
        setError(err.message);
      } finally {
        setIsConnectingRepo(false);
      }
    }

    function buildAgentPayload(extra) {
      return Object.assign(
        {
          api_key: settings.apiKey,
          model: settings.model,
          profile: settings.profile,
          approval_mode: settings.approvalMode,
          plan_mode: settings.planMode,
          temperature: Number(settings.temperature),
          max_tokens: Number(settings.maxTokens),
          workspace_root: settings.workspaceRoot,
          system_prompt_override: settings.promptOverride,
          checkpoint: checkpoint,
        },
        extra || {}
      );
    }

    async function handleSendPrompt() {
      if (chatDisabled) {
        return;
      }
      if (!draft.trim()) {
        setError('Write a prompt for the agent first.');
        return;
      }
      if (!settings.workspaceRoot.trim()) {
        setError('Connect a repository or set a workspace root before starting a turn.');
        return;
      }
      setIsSending(true);
      setError('');
      setNotice('');
      const userMessage = {
        id: uid('user'),
        role: 'user',
        content: draft.trim(),
        activity: [],
        timestamp: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' }),
      };
      setMessages(function (current) {
        return current.concat([userMessage]);
      });
      try {
        const result = await postJson('/api/agent/start', buildAgentPayload({ prompt: draft.trim() }));
        setMessages(function (current) {
          return current.concat([messageFromResult(result)]);
        });
        setCheckpoint(result.checkpoint || null);
        setPendingApproval(result.pending_approval || null);
        setDraft('');
      } catch (err) {
        setError(err.message);
      } finally {
        setIsSending(false);
      }
    }

    async function handleApprovalDecision(approved) {
      if (!pendingApproval) {
        return;
      }
      setIsSending(true);
      setError('');
      try {
        const result = await postJson('/api/agent/resume', buildAgentPayload({ approved: approved }));
        setMessages(function (current) {
          if (!current.length) {
            return [messageFromResult(result)];
          }
          const next = current.slice();
          const lastIndex = next.length - 1;
          if (next[lastIndex].role === 'assistant') {
            next[lastIndex] = mergeMessageResult(next[lastIndex], result);
            return next;
          }
          return next.concat([messageFromResult(result)]);
        });
        setCheckpoint(result.checkpoint || null);
        setPendingApproval(result.pending_approval || null);
      } catch (err) {
        setError(err.message);
      } finally {
        setIsSending(false);
      }
    }

    function clearConversation() {
      setMessages([]);
      setCheckpoint(null);
      setPendingApproval(null);
      setNotice('Conversation cleared. Your repository connection is still available.');
      setError('');
    }

    return h(
      'div',
      { className: 'shell' },
      h(
        'div',
        { className: 'layout' },
        h(
          'aside',
          { className: 'sidebar' },
          h('div', null,
            h('h1', null, 'DeepSeek Agent'),
            h('p', { className: 'panel-copy' }, 'A React workspace for running the shared coding agent against a live git repository.')
          ),
          h(
            'div',
            { className: 'field-grid' },
            h('div', { className: 'field' },
              h('label', null, 'GitHub URL Or Local Path'),
              h('input', {
                value: settings.repoSource,
                placeholder: 'https://github.com/owner/repo or D:\\code\\repo',
                onChange: function (event) { updateSetting('repoSource', event.target.value); },
              })
            ),
            h('div', { className: 'row' },
              h('div', { className: 'field' },
                h('label', null, 'Branch'),
                h('input', {
                  value: settings.repoBranch,
                  placeholder: 'main',
                  onChange: function (event) { updateSetting('repoBranch', event.target.value); },
                })
              ),
              h('div', { className: 'field' },
                h('label', null, 'Workspace Root'),
                h('input', {
                  value: settings.workspaceRoot,
                  placeholder: 'Filled after repo connect',
                  onChange: function (event) { updateSetting('workspaceRoot', event.target.value); },
                })
              )
            ),
            h('button', {
              className: 'button button-primary',
              onClick: handleConnectRepository,
              disabled: isConnectingRepo,
            }, isConnectingRepo ? 'Connecting...' : 'Connect Repository'),
            h('div', { className: 'field' },
              h('label', null, 'DeepSeek API Key'),
              h('input', {
                type: 'password',
                value: settings.apiKey,
                placeholder: 'Stored only in this browser tab',
                onChange: function (event) { updateSetting('apiKey', event.target.value); },
              })
            ),
            h('div', { className: 'row' },
              h('div', { className: 'field' },
                h('label', null, 'Model'),
                h('select', {
                  value: settings.model,
                  onChange: function (event) { updateSetting('model', event.target.value); },
                }, [
                  h('option', { key: 'chat', value: 'deepseek-chat' }, 'deepseek-chat'),
                  h('option', { key: 'coder', value: 'deepseek-coder' }, 'deepseek-coder'),
                  h('option', { key: 'reasoner', value: 'deepseek-reasoner' }, 'deepseek-reasoner'),
                ])
              ),
              h('div', { className: 'field' },
                h('label', null, 'Profile'),
                h('select', {
                  value: settings.profile,
                  onChange: function (event) { updateSetting('profile', event.target.value); },
                }, [
                  h('option', { key: 'agent', value: 'agent' }, 'agent'),
                  h('option', { key: 'generate', value: 'generate' }, 'generate'),
                  h('option', { key: 'explain', value: 'explain' }, 'explain'),
                  h('option', { key: 'review', value: 'review' }, 'review'),
                  h('option', { key: 'test', value: 'test' }, 'test'),
                ])
              )
            ),
            h('div', { className: 'row' },
              h('div', { className: 'field' },
                h('label', null, 'Approval'),
                h('select', {
                  value: settings.approvalMode,
                  onChange: function (event) { updateSetting('approvalMode', event.target.value); },
                }, [
                  h('option', { key: 'balanced', value: 'balanced' }, 'balanced'),
                  h('option', { key: 'ask', value: 'ask' }, 'ask'),
                  h('option', { key: 'autonomous', value: 'autonomous' }, 'autonomous'),
                ])
              ),
              h('div', { className: 'field' },
                h('label', null, 'Temperature'),
                h('input', {
                  type: 'number',
                  min: '0',
                  max: '2',
                  step: '0.1',
                  value: settings.temperature,
                  onChange: function (event) { updateSetting('temperature', event.target.value); },
                })
              )
            ),
            h('div', { className: 'row' },
              h('div', { className: 'field' },
                h('label', null, 'Max Tokens'),
                h('input', {
                  type: 'number',
                  min: '256',
                  step: '256',
                  value: settings.maxTokens,
                  onChange: function (event) { updateSetting('maxTokens', event.target.value); },
                })
              ),
              h('label', { className: 'toggle' },
                h('input', {
                  type: 'checkbox',
                  checked: settings.planMode,
                  onChange: function (event) { updateSetting('planMode', event.target.checked); },
                }),
                h('span', null, 'Plan mode only')
              )
            ),
            h('div', { className: 'field' },
              h('label', null, 'Advanced Prompt Override'),
              h('textarea', {
                value: settings.promptOverride,
                placeholder: 'Optional extra system guidance for this browser session',
                onChange: function (event) { updateSetting('promptOverride', event.target.value); },
              })
            )
          )
        ),
        h(
          'main',
          { className: 'main-panel' },
          h('div', { className: 'hero' },
            h('div', null,
              h('h2', null, 'Repository-Aware React Workspace'),
              h('p', null, 'Connect a GitHub repository, let the shared runtime inspect it, and handle risky actions with the same resumable approval flow as the CLI and desktop app.')
            ),
            h('button', { className: 'button button-secondary', onClick: clearConversation }, 'Clear Chat')
          ),
          connectedRepo ? h('section', { className: 'repo-card' },
            h('div', { className: 'panel-title' }, connectedRepo.repo_name),
            h('p', { className: 'panel-copy mono' }, connectedRepo.workspace_root),
            h('div', { className: 'repo-meta' }, [
              h('span', { key: 'source-type', className: 'pill' }, connectedRepo.source_type),
              connectedRepo.branch ? h('span', { key: 'branch', className: 'pill pill-warm' }, 'branch: ' + connectedRepo.branch) : null,
              connectedRepo.repo_owner ? h('span', { key: 'owner', className: 'pill' }, connectedRepo.repo_owner) : null,
              connectedRepo.cloned ? h('span', { key: 'cloned', className: 'pill pill-warm' }, 'fresh clone') : null,
            ]),
            repoStatusLine ? h('p', { className: 'panel-copy mono' }, repoStatusLine) : null
          ) : h('section', { className: 'empty-state' },
            h('div', { className: 'panel-title' }, 'No repository connected yet'),
            h('p', { className: 'panel-copy' }, 'Paste a GitHub repository URL to clone it into the managed workspace, or point at an existing local git repository.')
          ),
          pendingApproval ? h('section', { className: 'approval-card' },
            h('div', { className: 'panel-title' }, 'Approval Needed'),
            h('p', { className: 'panel-copy' }, pendingApproval.reason),
            h('p', { className: 'mono' }, pendingApproval.tool_name),
            h('div', { className: 'composer-actions' },
              h('span', { className: 'composer-hint' }, 'The turn is paused exactly at the approval boundary.'),
              h('div', { className: 'row' },
                h('button', {
                  className: 'button button-primary',
                  onClick: function () { handleApprovalDecision(true); },
                  disabled: isSending,
                }, isSending ? 'Working...' : 'Approve'),
                h('button', {
                  className: 'button button-danger',
                  onClick: function () { handleApprovalDecision(false); },
                  disabled: isSending,
                }, 'Deny')
              )
            )
          ) : null,
          h('section', { className: 'chat-log' },
            messages.length ? messages.map(function (message) {
              return h('article', {
                key: message.id,
                className: 'message ' + (message.role === 'user' ? 'message-user' : 'message-assistant'),
              },
                h('div', { className: 'message-header' },
                  h('span', null, message.role === 'user' ? 'You' : 'Agent'),
                  h('span', null, message.timestamp)
                ),
                h('div', { className: 'message-body' }, message.content),
                message.activity && message.activity.length ? h('div', { className: 'activity' },
                  message.activity.map(function (event, index) {
                    return h('div', { key: message.id + '-event-' + index, className: 'activity-item' },
                      h('strong', null, '[' + eventLabel(event.kind) + '] '),
                      event.message
                    );
                  })
                ) : null
              );
            }) : h('div', { className: 'empty-state' },
              h('div', { className: 'panel-title' }, 'No conversation yet'),
              h('p', { className: 'panel-copy' }, 'Try: review a module, draft a plan, trace a bug, or generate tests for the connected repository.')
            )
          ),
          h('section', { className: 'composer' },
            notice ? h('div', { className: 'notice' }, notice) : null,
            error ? h('div', { className: 'error' }, error) : null,
            h('textarea', {
              value: draft,
              placeholder: 'Ask the agent to inspect, review, plan, or patch the connected repository...',
              onChange: function (event) { setDraft(event.target.value); },
              disabled: chatDisabled,
            }),
            h('div', { className: 'composer-actions' },
              h('span', { className: 'composer-hint' }, pendingApproval ? 'Finish the approval decision to continue.' : 'The agent will inspect the repository before acting.'),
              h('button', {
                className: 'button button-primary',
                onClick: handleSendPrompt,
                disabled: chatDisabled,
              }, isSending ? 'Working...' : 'Send Prompt')
            )
          )
        )
      )
    );
  }

  ReactDOM.createRoot(document.getElementById('root')).render(h(App));
})();