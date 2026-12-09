#! python3
import Sofa
from SofaRuntime import Timer


# This controller will extract the timer records from the simulation at each steps
class TimerController(Sofa.Core.Controller):

    def __init__(self, *args, **kwargs):
        Sofa.Core.Controller.__init__(self, *args, **kwargs)

        # This is needed to avoid a conflict with the timer of runSofa
        self.use_sofa_profiler_timer = False

    def onAnimateBeginEvent(self, event):
        if Timer.isEnabled('Animate'):
            # The 'Animate' timer that SOFA is supposed to start is already running, we can use it directly
            self.use_sofa_profiler_timer = True
        else:
            # SOFA did not start the 'Animate' timer (e.g., when batch UI and no computation time sampling):
            # we need to start another one manually
            Timer.setEnabled("cg_timer", True)
            Timer.begin("cg_timer")

    def onAnimateEndEvent(self, event):
        try:
            records = Timer.getRecords("Animate" if self.use_sofa_profiler_timer else "cg_timer")

            # The 'Animate' timer is started by the GUI before the simulation step, so the step
            # records are nested under 'Simulation::animate'. The manual 'cg_timer' is started
            # inside the step, so the records are directly at its level.
            step = records.get('Simulation::animate', records)

            # With the NewtonRaphson time integrator, the Newton iterations are steps of the
            # animation loop itself: 'NewtonStep' is a dict when there was a single iteration,
            # a list otherwise
            newton_steps = step['NewtonStep']
            if not isinstance(newton_steps, list):
                newton_steps = [newton_steps]

            # The timer is still running when this event is received: the step has no 'total_time'
            # yet. Use the end of the last Newton iteration as the solve duration.
            solve_time = newton_steps[-1]['end_time']
            nb_iterations = int(step['nb_iterations'])
            print(f"Newton solve took {solve_time:.2f} ms ({nb_iterations} iterations, residual {step['residual']:.3g})")

            for i, newton_step in enumerate(newton_steps):
                total_time = newton_step['total_time']
                CG_iterations = newton_step['solveLinearEquation']['Mechanical (meca)']['MBKSolve']['CG iterations']
                print(f"  Newton iteration #{i} took {total_time:.2f} ms using {int(CG_iterations)} CG iterations")
        finally:
            # Always close the manual timer, even if the records were not as expected,
            # otherwise the timer stack of SOFA is left unbalanced
            if not self.use_sofa_profiler_timer:
                Timer.end("cg_timer")


# Scene creation - This is automatically called by SofaPython3 when using runSofa
def createScene(root):
    root.dt = 0.01

    # List of required plugins
    root.addObject("RequiredPlugin", pluginName=[
        'Sofa.Component.Constraint.Projective',
        'Sofa.Component.Engine.Select',
        'Sofa.Component.LinearSolver.Iterative',
        'Sofa.Component.MechanicalLoad',
        'Sofa.Component.IntegrationScheme.Backward',
        'Sofa.Component.SolidMechanics.FEM.Elastic',
        'Sofa.Component.StateContainer',
        'Sofa.Component.Topology.Container.Dynamic',
        'Sofa.Component.Topology.Container.Grid',
        'Sofa.Component.Visual'
    ])

    # AnimationLoop
    root.addObject('NewtonRaphson' ,  maxNbIterationsNewton=5,
                   maxNbIterationsLineSearch=1, alwaysAdvanceTime=True)

    # Visual style
    root.addObject('VisualStyle', displayFlags='showBehaviorModels showForceFields')

    # Add the python controller in the scene
    root.addObject(TimerController())

    # Create a grid topology of 10x10x60 centered on (0,0,0)
    root.addObject('RegularGridTopology', name='grid', min=[-5, -5, -30], max=[5, 5, 30], n=[6, 6, 16])

    # Create our mechanical node
    with root.addChild("meca") as meca:
        meca.addObject("StaticEquilibriumIntegrationScheme")
        meca.addObject("CGLinearSolver", iterations=25, tolerance=1e-5, threshold=1e-5)

        meca.addObject('MechanicalObject', name='mo', position='@../grid.position')
        meca.addObject('HexahedronSetTopologyContainer', name='mechanical_topology', src='@../grid')
        meca.addObject('HexahedronFEMForceField', youngModulus=3000, poissonRatio=0)

        meca.addObject('BoxROI', name='base_roi', box=[-5.01, -5.01, -30.01, 30.01, 30.01, -29.99])
        meca.addObject('BoxROI', name='top_roi', box=[-5.01, -5.01, +29.99, 5.01, 5.01, +30.01],
                       quad='@mechanical_topology.quads')

        meca.addObject('FixedProjectiveConstraint', indices='@base_roi.indices')
        meca.addObject('QuadSetGeometryAlgorithms')
        meca.addObject('QuadPressureForceField', pressure=[0, -30, 0], quadList='@top_roi.quadInROI', showForces=False)


# When not using runSofa, this main function will be called python
def main():
    root = Sofa.Core.Node("root")
    createScene(root)
    Sofa.Simulation.initRoot(root)

    # Run the simulation for 5 steps
    for iteration in range(5):
        print(f'Iteration #{iteration}')
        Sofa.Simulation.animate(root, root.dt.value)


if __name__ == '__main__':
    main()
