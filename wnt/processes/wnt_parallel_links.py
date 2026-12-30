"""Label links joining the same pair of network nodes."""

from .base import WntCoreAlgorithm
from .typed_graph import configure, process


class ParallelLinksAlgorithm(WntCoreAlgorithm):
    def name(self):
        return 'parallel_links'

    def displayName(self):
        return self.tr('Detect parallel links')

    def group(self):
        return self.tr('Graph')

    def groupId(self):
        return 'graph'

    def createInstance(self):
        return ParallelLinksAlgorithm()

    def shortHelpString(self):
        return self.tr('''<p>Groups pipes, pumps and valves that join the same two nodes in either direction.</p>
<p>parallel_count includes the link itself. parallel_id is shared by the members of each group and is empty for single links, loops and missing endpoints.</p>''')

    def initAlgorithm(self, config=None):
        configure(self)

    def processAlgorithm(self, parameters, context, feedback):
        return process(self, parameters, context, feedback)
