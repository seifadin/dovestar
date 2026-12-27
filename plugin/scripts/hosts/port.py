"""The host port: what the guards read from a host, in Dovestar's own words, and what they answer.

An adapter is a module with these names:
  read(data)                 an Event from one hook call's JSON object
  judges_call(entry)         whether a stage (its entry in stages.json) judges a tool call
  reply(entry, denial, text, shown)  a Reply: how this host is told to stop the call, or what to add to the
                             conversation; shown: a line for the user himself, where the host shows one
  turns(path)                [(context tokens, model ID)] of the main session's responses in a transcript, or None
  usage(path, since, agent)  [{model, at, input, output, cacheRead, cacheWrite}] of the model responses in a transcript
                             from a time on (seconds since the epoch; 0: all of them), or None; agent: the
                             transcript is a subagent's own
  policy()                   {models, denied, effort}: the models an administrator allows and denies (None: no list) and
                             the highest effort allowed (None: no cap), as far as the host's own files say
  forced_effort()            the effort the host gives every agent whatever a call asks, or None
  version()                  the host program's version, or None when it can't be read
  typed(path, prompt_id)     the texts of the work owner's messages under this id in the transcript (several, where a
                             message sent during a turn carries that turn's id); None when no line has the id, or none
                             was given; False when the transcript can't tell (it can't be read, or has no such ids)
  variables_file()           the file whose lines the host runs before each later shell command, or None
  settings_files(project)    the settings files whose content the guards depend on
  loosened(path)             what a settings file says that turns the guards, or a limit they count on, off: plain
                             phrases; an empty list for none
  protects(path)             what a settings file says that keeps them on: plain phrases, whose loss loosens them too
  sandbox(project)           {on, excluded}: how the host's own sandbox for shell commands is set
  SHELL_TOOLS                the names of its tools that run a shell command
  MAIN_SHELL                 the one of them a project's own delivery tools never name
  HANDOVER_TOOLS             patterns for the names of its tools that hand work over
  FILE_TOOLS                 the names of those that only send files to the work owner
  MESSAGE_TOOLS              the names of those that speak to an agent already started
  sends_nothing(tool, given) whether a tool is known to hand nothing over
  keeps_record(tool, given)  whether a call only keeps a record beside the work, so it hands nothing over
  writes_handoff(tool, given)  whether a call writes the handoff another chat continues from
  concerns(entry, event)     whether a stage has anything to judge in this event
  NAME                       the host's name, for a message
  WIRING                     the steps from the plugin's folder to the file that wires its hooks
  ABSENT                     the stages it has no hook for
  UNHEARD                    the events (as stages.json names them) whose notes never reach the model: they are kept
                             for the work owner's next message, or, with CARRIES, for the next hook that is heard
  CARRIES                    whether that next hook is wired as the stage `carried`, because not even the hook of his
                             message is heard: then also keep(session, event, text) and take(session), which hold them
                             till then, and telling(event, data, text), that hook's answer with them, or ""
                             where it can't tell them
  began(data)                where an agent's calls name only the agent: keeps which chat started it (the stage
                             `agent-began`)
  KNOWS_LEVELS               whether the levels' models are this host's, so that a model can be judged by them
  LOADS_AGENTS               whether the plugin's agents run there, the one that judges a yes in other words included
  PUSHES_OFF                 whether git's pushes are turned off by changing a command (pushes_off.py): "on", "asked"
                             (once the user turns it on), or None where that isn't done
  with_command(answer, event, command)  a Reply to a shell call that also tells the host to run this command instead
  UNSEEN                     what the guards don't see in this host, for the reminder, or None
  START_NOTE                 what the session is told when the guards start, {root} being the plugin's folder, or None
  process()                  what tells the host process that runs this hook from any other, or None

An Event is read lazily: a field is looked up when a check asks for it, so a malformed one fails that check
alone. A field the host doesn't give is None (or its empty form), and the check that needs it says so.
"""
import abc
from typing import NamedTuple

# The kinds of tool call the guards tell apart.
SHELL, POWERSHELL, WRITE, AGENT, OTHER = "shell", "powershell", "write", "agent", "other"


class Reply(NamedTuple):
    out: str      # for the host's context
    err: str      # for the model, when the call is stopped
    status: int


class Event(abc.ABC):
    """One hook call. The tool call it is about, when there is one: its kind, name and fields."""

    # ----- the session
    session = cwd = agent_id = None   # the chat, the folder the call runs in, the subagent that makes it
    prompt = prompt_id = None         # the work owner's message, and its id
    source = None                     # how the session started
    transcript = scratchpad = None    # the session's record and its scratch folder
    agent_role = None                 # the role the host names for the subagent, with its plugin prefix
    model = effort = None             # what the session (or the subagent that makes the call) really runs on
    agent_transcript = None           # a stopped subagent's own record
    limited = False                   # whether the turn ended because the plan's usage limit was reached
    calls = ()                        # the calls of a finished batch, an Event each
    changed_file = None               # the settings file that changed

    # ----- the tool call
    tool = kind = call_id = None
    raw_input = None                  # as given, for the hand-over reading
    stray = None                      # by an unknown agent: the chats it could belong to, () when none is known
    names_agents = True               # whether starting an agent gives its id, and an agent's calls carry it

    @property
    def writes(self):
        """The call once for each file it writes, each an Event of its own."""
        return (self,)

    @property
    @abc.abstractmethod
    def command(self):
        """The shell command, as given: "" when there is none, None when the input can't be read."""

    @property
    @abc.abstractmethod
    def description(self):
        """What the call says it is for."""

    @property
    @abc.abstractmethod
    def written_path(self):
        """The file the call writes, or None."""

    @property
    @abc.abstractmethod
    def written_texts(self):
        """The texts the call writes."""

    @property
    @abc.abstractmethod
    def brief(self):
        """The brief of the agent the call starts, or ""."""

    @property
    @abc.abstractmethod
    def started_role(self):
        """The role of the agent the call starts, with its plugin prefix."""

    @property
    @abc.abstractmethod
    def started_model(self):
        """The model the call starts an agent on."""

    @property
    @abc.abstractmethod
    def started_effort(self):
        """The effort the call starts an agent at."""

    @property
    @abc.abstractmethod
    def started_skill(self):
        """The skill the call starts, with its plugin prefix, or None."""

    # ----- what the call gave back
    @property
    @abc.abstractmethod
    def failed(self):
        """Whether the response shows that the command failed or was interrupted; for a host that may not say how a
        command ended, also whenever it doesn't."""

    @property
    @abc.abstractmethod
    def in_background(self):
        """Whether the call only started its work, which has not finished."""

    @property
    @abc.abstractmethod
    def started_agent_id(self):
        """The id of the agent the call started."""

    @property
    @abc.abstractmethod
    def given_model(self):
        """The model the host really started the agent on, or None."""

    @property
    @abc.abstractmethod
    def output(self):
        """All the text the call gave back."""
