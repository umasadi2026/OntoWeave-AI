"""Explorer-only styles using the installed component's public dump interface."""
from st_link_analysis import NodeStyle,EdgeStyle


DOMAINS={'Clinical':('#087F85','person'),'Revenue':('#5D65CE','receipt'),'Operational':('#DA913C','settings'),'Document':('#8B6AD9','description')}
SHAPES={'Clinical':'ellipse','Revenue':'roundrectangle','Operational':'diamond','Document':'hexagon'}
SHAPE_LABELS={'Clinical':'Circle','Revenue':'Rounded square','Operational':'Diamond','Document':'Hexagon'}


class ExplorerNodeStyle(NodeStyle):
    def __init__(self,domain,entity=False):
        color,icon=DOMAINS[domain]
        super().__init__(domain,color=color,caption='name',icon=icon)
        self.domain=domain;self.entity=entity
    def dump(self):
        result=super().dump();size=64 if self.entity else 80
        result['style'].update({'width':size,'height':size,'shape':SHAPES[self.domain],
            'border-width':3,'border-color':'#FFFFFF','font-size':14 if self.entity else 18,
            'font-weight':600,'font-family':'Arial, sans-serif','color':'#14283F',
            'text-valign':'bottom','text-halign':'center','text-margin-y':10,
            'text-wrap':'wrap','text-max-width':160,'line-height':1.2,
            'text-background-color':'#FFFFFF','text-background-opacity':0.95,
            'text-background-padding':4,'text-background-shape':'roundrectangle',
            'min-zoomed-font-size':0,'background-width':'52%','background-height':'52%'})
        return result


class ExplorerSelectionStyle(NodeStyle):
    def __init__(self):super().__init__('Selected')
    def dump(self):
        return dict(selector='node:selected',style={'border-color':'#14283F','border-width':7,
            'underlay-color':'#22B8B0','underlay-opacity':0.18,'underlay-padding':10,
            'font-weight':700,'z-index':10})


class ExplorerEdgeStyle(EdgeStyle):
    def __init__(self,entity=False):
        super().__init__('Approved role',color='#7C91A7',caption='role',directed=True,labeled=None,curve_style='bezier')
        self.entity=entity
    def dump(self):
        result=super().dump()
        result['style'].update({'width':1.8,'arrow-scale':1.25,'font-size':10 if self.entity else 12,
            'font-family':'Arial, sans-serif','color':'#41566C','text-rotation':'none',
            'text-wrap':'wrap','text-max-width':150,'text-background-color':'#FFFFFF',
            'text-background-opacity':0.94,'text-background-padding':3,'line-height':1.15})
        return result


def explorer_styles(mode):
    entity=mode=='Entity instances'
    return [ExplorerNodeStyle(domain,entity) for domain in DOMAINS]+[ExplorerSelectionStyle()],[ExplorerEdgeStyle(entity)]


def explorer_layout(mode):
    common=dict(animate=False,fit=True,padding=42,nodeDimensionsIncludeLabels=True)
    if mode=='Concept graph':
        # Use the real directed edges; do not lay out a predetermined business map.
        return dict(common,name='dagre',rankDir='LR',rankSep=125,nodeSep=64,edgeSep=24,spacingFactor=1.05)
    # Moderate spacing/gravity keeps the bounded entity neighborhood from being
    # scattered across an enormous initial canvas. Native fit/zoom/drag stay enabled.
    return dict(common,name='cose',nodeRepulsion=14000,idealEdgeLength=110,
        gravity=0.3,componentSpacing=80,nodeOverlap=24,numIter=800,randomize=True)
