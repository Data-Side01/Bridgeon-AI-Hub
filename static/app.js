document.addEventListener('DOMContentLoaded', () => {
  // India Standard Time clock.
  const liveClocks = document.querySelectorAll('[data-live-clock]');
  if (liveClocks.length) {
    const updateClock = () => {
      const stamp = new Intl.DateTimeFormat('en-IN', {
        timeZone: 'Asia/Kolkata', dateStyle: 'medium', timeStyle: 'medium'
      }).format(new Date()) + ' IST';
      liveClocks.forEach((clock) => { clock.textContent = stamp; });
    };
    updateClock();
    window.setInterval(updateClock, 1000);
  }

  // Mobile navigation.
  const shell = document.getElementById('appShell');
  const setSidebarOpen = (open) => {
    if (!shell) return;
    shell.classList.toggle('sidebar-open', open);
    document.body.classList.toggle('nav-locked', open && window.innerWidth <= 820);
  };
  document.querySelectorAll('[data-sidebar-open]').forEach((button) => {
    button.addEventListener('click', (e) => {
      e.preventDefault();
      setSidebarOpen(!shell?.classList.contains('sidebar-open'));
    });
  });
  document.querySelectorAll('[data-sidebar-close]').forEach((element) => {
    element.addEventListener('click', () => setSidebarOpen(false));
  });
  document.querySelectorAll('.sidebar .nav-link, .sidebar .side-settings').forEach((link) => {
    link.addEventListener('click', () => {
      if (window.innerWidth <= 820) setSidebarOpen(false);
    });
  });
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape' && shell?.classList.contains('sidebar-open')) setSidebarOpen(false);
  });
  window.addEventListener('resize', () => {
    if (window.innerWidth > 820 && shell?.classList.contains('sidebar-open')) setSidebarOpen(false);
  });

  // Password visibility toggle.
  document.querySelectorAll('[data-toggle-password]').forEach((button) => {
    button.addEventListener('click', () => {
      const input = document.getElementById(button.dataset.togglePassword);
      if (!input) return;
      const visible = input.type === 'text';
      input.type = visible ? 'password' : 'text';
      button.textContent = visible ? 'Show' : 'Hide';
    });
  });

  // Client-side table filtering.
  document.querySelectorAll('[data-table-search]').forEach((input) => {
    input.addEventListener('input', () => {
      const table = document.getElementById(input.dataset.tableSearch);
      if (!table) return;
      const query = input.value.toLowerCase().trim();
      table.querySelectorAll('tbody tr').forEach((row) => {
        row.hidden = !row.textContent.toLowerCase().includes(query);
      });
    });
  });

  // Multi-date leave picker. Current day and later dates are selectable; past days are disabled.
  const leaveCalendar = document.querySelector('[data-leave-calendar]');
  if (leaveCalendar) {
    const host = leaveCalendar.querySelector('[data-calendar-days]');
    const label = leaveCalendar.querySelector('[data-calendar-month]');
    const previousButton = leaveCalendar.querySelector('[data-calendar-prev]');
    const nextButton = leaveCalendar.querySelector('[data-calendar-next]');
    const form = document.querySelector('[data-leave-form]');
    const hidden = form?.querySelector('[data-selected-dates]');
    const selectedHost = leaveCalendar.querySelector('[data-leave-selected]');
    const countLabel = form?.querySelector('[data-selected-count]');
    const submitButton = form?.querySelector('[data-leave-submit]');
    const pendingModal = document.querySelector('[data-pending-leave-modal]');
    const pendingTitle = pendingModal?.querySelector('[data-pending-title]');
    const pendingDate = pendingModal?.querySelector('[data-pending-date]');
    const pendingDates = pendingModal?.querySelector('[data-pending-dates]');
    const pendingReason = pendingModal?.querySelector('[data-pending-reason]');
    const pendingLeaveId = pendingModal?.querySelector('[data-pending-leave-id]');
    const closePendingModal = () => pendingModal?.classList.add('hidden');
    pendingModal?.querySelectorAll('[data-pending-close]').forEach((el) => el.addEventListener('click', closePendingModal));
    document.addEventListener('keydown', (e) => {
      if (e.key === 'Escape' && pendingModal && !pendingModal.classList.contains('hidden')) closePendingModal();
    });
    const todayKey = leaveCalendar.dataset.today;
    const calendarEvents = (() => {
      try { return JSON.parse(leaveCalendar.dataset.calendarEvents || '{}'); }
      catch { return {}; }
    })();
    const [ty, tm, td] = todayKey.split('-').map(Number);
    const today = new Date(ty, tm - 1, td);
    const view = new Date(ty, tm - 1, 1);
    const selected = new Set();

    const iso = (value) => `${value.getFullYear()}-${String(value.getMonth() + 1).padStart(2, '0')}-${String(value.getDate()).padStart(2, '0')}`;
    const parse = (value) => {
      const [year, month, day] = value.split('-').map(Number);
      return new Date(year, month - 1, day);
    };
    const nice = (value) => new Intl.DateTimeFormat('en-IN', { day: 'numeric', month: 'short', year: 'numeric' }).format(parse(value));

    const syncSelection = () => {
      const days = [...selected].sort();
      hidden.value = days.join(',');
      countLabel.textContent = `${days.length} ${days.length === 1 ? 'day' : 'days'} selected`;
      submitButton.disabled = days.length === 0;
      selectedHost.replaceChildren();
      if (!days.length) {
        const empty = document.createElement('span');
        empty.className = 'leave-selection-empty';
        empty.textContent = 'Selected dates will appear here.';
        selectedHost.append(empty);
        return;
      }
      days.forEach((day) => {
        const chip = document.createElement('span');
        chip.className = 'leave-date-chip';
        const text = document.createElement('span');
        text.textContent = nice(day);
        const remove = document.createElement('button');
        remove.type = 'button';
        remove.setAttribute('aria-label', `Remove ${nice(day)}`);
        remove.textContent = '×';
        remove.addEventListener('click', () => { selected.delete(day); render(); });
        chip.append(text, remove);
        selectedHost.append(chip);
      });
    };

    const render = () => {
      label.textContent = new Intl.DateTimeFormat('en-IN', { month: 'long', year: 'numeric' }).format(view);
      host.replaceChildren();
      const first = new Date(view.getFullYear(), view.getMonth(), 1);
      const offset = (first.getDay() + 6) % 7;
      const count = new Date(view.getFullYear(), view.getMonth() + 1, 0).getDate();
      const cells = Math.ceil((offset + count) / 7) * 7;
      for (let index = 0; index < cells; index += 1) {
        const dayNumber = index - offset + 1;
        const dayDate = new Date(view.getFullYear(), view.getMonth(), dayNumber);
        const key = iso(dayDate);
        const button = document.createElement('button');
        button.type = 'button';
        button.className = 'leave-calendar-day';
        const dayNum = document.createElement('span');
        dayNum.className = 'leave-day-num';
        dayNum.textContent = String(dayDate.getDate());
        button.append(dayNum);
        const inMonth = dayDate.getMonth() === view.getMonth();
        if (!inMonth) button.classList.add('outside-month');
        const isPast = key < todayKey;
        if (isPast || !inMonth) {
          button.disabled = true;
          if (isPast) button.classList.add('past-day');
        }
        const ev = inMonth ? calendarEvents[key] : null;
        if (ev) {
          button.classList.add(`has-${ev.kind}`);
          if (ev.title) button.title = ev.title;
          const badge = document.createElement('span');
          badge.className = `leave-day-badge badge-${ev.kind}`;
          badge.textContent = ev.label;
          button.append(badge);
          if (ev.kind === 'leave-approved') {
            button.disabled = true;
          } else if (ev.kind === 'leave-pending') {
            button.disabled = false;
          }
        }
        if (selected.has(key)) button.classList.add('selected');
        if (key === todayKey) button.classList.add('today');
        button.addEventListener('click', () => {
          if (ev && ev.kind === 'leave-pending' && pendingModal) {
            if (pendingTitle) pendingTitle.textContent = `${ev.leave_type || 'Leave'} leave (Pending)`;
            if (pendingDate) pendingDate.textContent = nice(key);
            if (pendingDates) pendingDates.textContent = ev.dates_label || nice(key);
            if (pendingReason) pendingReason.textContent = ev.reason || '—';
            if (pendingLeaveId) pendingLeaveId.value = String(ev.leave_id || '');
            pendingModal.classList.remove('hidden');
            return;
          }
          if (button.disabled) return;
          if (selected.has(key)) selected.delete(key);
          else selected.add(key);
          render();
        });
        host.append(button);
      }
      previousButton.disabled = false;
      syncSelection();
    };

    previousButton.addEventListener('click', () => {
      view.setMonth(view.getMonth() - 1);
      render();
    });
    nextButton.addEventListener('click', () => { view.setMonth(view.getMonth() + 1); render(); });
    form?.addEventListener('submit', (event) => {
      if (!hidden.value) {
        event.preventDefault();
        window.alert('Choose at least one date on the calendar.');
      }
    });
    render();
  }

  // WhatsApp-style direct messaging. Advisor threads are isolated by student ID;
  // students only ever receive the assigned advisor's one-to-one thread.
  const chatShell = document.querySelector('[data-chat-shell]');
  if (chatShell) {
    const messagesHost = chatShell.querySelector('[data-chat-messages]');
    const form = chatShell.querySelector('[data-chat-form]');
    const input = chatShell.querySelector('[data-chat-input]');
    const endpoint = chatShell.dataset.chatUrl;
    const overviewEndpoint = chatShell.dataset.chatOverviewUrl || '';
    const csrfToken = form.querySelector('input[name="csrf_token"]')?.value || '';
    const statusBox = document.createElement('div');
    statusBox.className = 'chat-inline-status';
    statusBox.setAttribute('role', 'status');
    statusBox.setAttribute('aria-live', 'polite');
    statusBox.hidden = true;
    form.parentElement.insertBefore(statusBox, form);
    let lastMessageId = 0;
    let sending = false;

    const scrollToBottom = () => { messagesHost.scrollTop = messagesHost.scrollHeight; };
    const renderMessages = (messages) => {
      const nearBottom = messagesHost.scrollHeight - messagesHost.scrollTop - messagesHost.clientHeight < 100;
      messagesHost.replaceChildren();
      if (!messages.length) {
        const empty = document.createElement('div');
        empty.className = 'chat-empty-state';
        const title = document.createElement('b');
        title.textContent = 'Start the conversation';
        const body = document.createElement('p');
        body.textContent = 'Send a message to discuss progress, attendance, projects or learning support.';
        empty.append(title, body);
        messagesHost.append(empty);
        lastMessageId = 0;
        return;
      }
      let previousDay = '';
      messages.forEach((message) => {
        const dayLabel = message.day_label || 'Conversation';
        if (dayLabel !== previousDay) {
          const divider = document.createElement('div');
          divider.className = 'chat-day-divider';
          const dividerLabel = document.createElement('span');
          dividerLabel.textContent = dayLabel;
          divider.append(dividerLabel);
          messagesHost.append(divider);
          previousDay = dayLabel;
        }
        const row = document.createElement('div');
        row.className = `chat-line ${message.mine ? 'chat-line-mine' : ''}`;
        row.dataset.messageId = String(message.id);
        const bubble = document.createElement('div');
        bubble.className = 'chat-message-bubble';
        const body = document.createElement('p');
        body.textContent = message.message;
        const meta = document.createElement('div');
        meta.className = 'chat-message-meta';
        const time = document.createElement('span');
        time.textContent = message.created_at;
        meta.append(time);
        if (message.mine) {
          const ticks = document.createElement('span');
          ticks.className = 'chat-tick';
          ticks.textContent = message.is_read ? '✓✓' : '✓';
          meta.append(ticks);
        }
        bubble.append(body, meta);
        row.append(bubble);
        messagesHost.append(row);
        lastMessageId = Math.max(lastMessageId, Number(message.id));
      });
      if (nearBottom) scrollToBottom();
    };

    const refreshAdvisorRoster = async () => {
      if (!overviewEndpoint) return;
      try {
        const response = await fetch(overviewEndpoint, { headers: { 'Accept': 'application/json' }, credentials: 'same-origin' });
        if (!response.ok) return;
        const payload = await response.json();
        const contacts = new Map([...document.querySelectorAll('[data-chat-contact]')].map((node) => [node.dataset.studentId, node]));
        (payload.conversations || []).forEach((item) => {
          const node = contacts.get(String(item.student_id));
          if (!node) return;
          const preview = node.querySelector('[data-chat-preview]');
          const time = node.querySelector('[data-chat-time]');
          const unread = node.querySelector('[data-chat-unread]');
          if (preview) preview.textContent = item.last_message || 'Start a conversation';
          if (time) time.textContent = item.last_message_time || '';
          if (unread) {
            unread.textContent = String(item.unread || '');
            unread.hidden = !(item.unread > 0);
          }
        });
        // Keep the most recently active conversation at the top, like a messaging app.
        (payload.conversations || []).forEach((item) => {
          const node = contacts.get(String(item.student_id));
          if (node) node.parentElement.append(node);
        });
      } catch (_error) {
        // Keep the last known roster visible during a temporary network issue.
      }
    };

    const refreshMessages = async () => {
      try {
        const response = await fetch(endpoint, { headers: { 'Accept': 'application/json' }, credentials: 'same-origin' });
        if (!response.ok) return;
        const payload = await response.json();
        renderMessages(payload.messages || []);
        await refreshAdvisorRoster();
      } catch (_error) {
        // The current transcript remains visible during a temporary network issue.
      }
    };

    const sendMessage = async () => {
      const message = input.value.trim();
      if (!message || sending) return;
      sending = true;
      const sendButton = form.querySelector('button[type="submit"]');
      sendButton.disabled = true;
      try {
        const response = await fetch(endpoint, {
          method: 'POST',
          credentials: 'same-origin',
          headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrfToken, 'Accept': 'application/json' },
          body: JSON.stringify({ message }),
        });
        const payload = await response.json();
        if (!response.ok) throw new Error(payload.error || 'Message could not be sent.');
        input.value = '';
        input.style.height = 'auto';
        statusBox.hidden = true;
        statusBox.textContent = '';
        await refreshMessages();
        scrollToBottom();
      } catch (error) {
        statusBox.textContent = error.message || 'Message could not be sent. Check your connection and try again.';
        statusBox.hidden = false;
      } finally {
        sending = false;
        sendButton.disabled = false;
        input.focus();
      }
    };

    form.addEventListener('submit', (event) => { event.preventDefault(); sendMessage(); });
    input.addEventListener('keydown', (event) => {
      if (event.key === 'Enter' && !event.shiftKey) {
        event.preventDefault();
        sendMessage();
      }
    });
    input.addEventListener('input', () => {
      input.style.height = 'auto';
      input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
    });
    const contactSearch = document.querySelector('[data-chat-search]');
    contactSearch?.addEventListener('input', () => {
      const query = contactSearch.value.toLowerCase().trim();
      document.querySelectorAll('[data-chat-contact]').forEach((contact) => {
        contact.hidden = !contact.dataset.name.includes(query);
      });
    });

    refreshMessages().then(scrollToBottom);
    window.setInterval(refreshMessages, 4000);
  }

  // Confirm destructive or irreversible actions.
  document.querySelectorAll('[data-confirm]').forEach((button) => {
    button.addEventListener('click', (event) => {
      if (!window.confirm(button.dataset.confirm)) event.preventDefault();
    });
  });

  // Dismiss transient notices without interrupting the page.
  document.querySelectorAll('.toast').forEach((toast) => {
    window.setTimeout(() => {
      toast.style.opacity = '0';
      toast.style.transform = 'translateY(-5px)';
      window.setTimeout(() => toast.remove(), 220);
    }, 6500);
  });
});
