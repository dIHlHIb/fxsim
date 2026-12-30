"""The parameter names known of each block type a design may hold; engine/parameter_door.py asks them before anything else reads a design.
Written by a program from the tables of the engine itself (the block registry, the .slx reader, the lowerings); a name that is missing
here is refused at the door, so a name a lowering starts to read is added here too. a test compares the two."""
NAMES = {
    'Abs': "LockScale OutDataTypeStr OutMax OutMin RndMeth SampleTime SaturateOnIntegerOverflow ZeroCross",
    'ActionPort': "InitializeStates",
    'Assertion': "AssertionFailFcn Enabled OutMax OutMin SampleTime StopWhenAssertionFail",
    'BandLimitedWhiteNoise': "AttributesFormatString BackgroundColor ContentPreviewEnabled Cov Description DropShadow FontName "
        "FontSize ForegroundColor Name NameLocation Orientation Position ShowName Tag Ts VectorParams1D seed",
    'Bias': "Bias OutMax OutMin SaturateOnIntegerOverflow",
    'BiquadFilter': "BiQuadCoeffs CoeffSource FilterObject FilterSource IC ICden ICnum IIRFiltStruct InputProcessing "
        "LockScale ScaleValueMode ScaleValues a0Flag accumFracLength accumMode accumWordLength allowOverrides "
        "denAccumFracLength denProdOutputFracLength firstCoeffFracLength firstCoeffMode firstCoeffWordLength "
        "memoryFracLength memoryMode memoryWordLength multiplicandFracLength multiplicandMode "
        "multiplicandWordLength optimizeScaleValues outputFracLength outputMode outputWordLength overflowMode "
        "prodOutputFracLength prodOutputMode prodOutputWordLength roundingMode scaleValueFracLength "
        "secondCoeffFracLength secondCoeffMode secondCoeffWordLength secondMemoryFracLength "
        "stageInputFracLength stageInputMode stageInputWordLength stageOutputFracLength stageOutputMode "
        "stageOutputWordLength",
    'BitClear': "OutMax OutMin iBit",
    'BitConcat': "OutMax OutMin numInputs",
    'BitReduce': "OutMax OutMin mode",
    'BitRotate': "N OutMax OutMin mode",
    'BitSet': "OutMax OutMin iBit",
    'BitShift': "N OutMax OutMin mode",
    'BitSlice': "OutMax OutMin lidx ridx",
    'BitwiseOperator': "BitMask BitMaskRealWorld NumInputPorts UseBitMask logicop",
    'BusAssignment': "AssignedSignals OutMax OutMin",
    'BusCreator': "ElementNames Inputs",
    'BusSelector': "OutputAsBus OutputSignals",
    'CICDecimation': "BPS FLPS M N R RateOptions filtFrom filterInternals filtobj framing ftype launchFVT outputFracLength "
        "outputWordLength",
    'CICInterpolation': "BPS FLPS InputProcessing M N OutputFrames R RateOptions filtFrom filterInternals filtobj framing "
        "ftype launchFVT outputFracLength outputWordLength",
    'ChirpSignal': "AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow FontName "
        "FontSize ForegroundColor Name NameLocation Orientation Position ShowName T Tag VectorParams1D f1 f2",
    'Clock': "AttributesFormatString BackgroundColor ContentPreviewEnabled Decimation Description DisplayTime "
        "DropShadow FontName FontSize ForegroundColor Name NameLocation Orientation Position ShowName Tag",
    'CompareToConstant': "OutDataTypeStr ZeroCross const relop",
    'CompareToZero': "OutDataTypeStr ZeroCross relop",
    'ComplexToMagnitudeAngle': "ApproximationMethod NumberOfIterations Output SampleTime ScaleReciprocalGainFactor",
    'ComplexToRealImag': "OutMax OutMin Output SampleTime",
    'Concatenate': "ConcatenateDimension Mode NumInputs OutMax OutMin ",
    'Constant': "LockScale OutDataTypeStr OutMax OutMin SampleTime Value VectorParams1D",
    'CounterFreeRunning': "NumBits tsamp",
    'CounterLimited': "tsamp uplimit",
    'DataStoreMemory': "DataStoreName InitialValue OutDataTypeStr",
    'DataStoreRead': "DataStoreName IndexOptions Indices OutputSizes Priority",
    'DataStoreWrite': "DataStoreName IndexOptions Indices OutputSizes Priority",
    'DataTypeConversion': "ConvertRealWorld LockScale OutDataTypeStr OutMax OutMin RndMeth SampleTime SaturateOnIntegerOverflow",
    'DataTypeDuplicate': "NumInputPorts OutMax OutMin",
    'DeadZone': "LinearizeAsGain LowerValue SampleTime SaturateOnIntegerOverflow UpperValue ZeroCross",
    'DeadZoneDynamic': "",
    'DecrementRealWorld': "OutMax OutMin ",
    'DecrementStoredInteger': "OutMax OutMin ",
    'Delay': "CodeGenStateStorageTypeQualifier DelayLength DelayLengthSource DelayLengthUpperLimit "
        "DiagnosticForDelayLength ExternalReset InitialCondition InitialConditionSource InputProcessing "
        "PreventDirectFeedthrough RemoveDelayLengthCheckInGeneratedCode SampleTime ShowEnablePort "
        "StateMustResolveToSignalObject StateName StateSignalObject StateStorageClass UseCircularBuffer",
    'Demux': "BusSelectionMode DisplayOption Outputs",
    'DetectChange': "InputProcessing OutDataTypeStr vinit",
    'DetectDecrease': "InputProcessing OutDataTypeStr vinit",
    'DetectFallNegative': "InputProcessing OutDataTypeStr vinit",
    'DetectFallNonpositive': "InputProcessing OutDataTypeStr vinit",
    'DetectIncrease': "InputProcessing OutDataTypeStr vinit",
    'DetectRiseNonnegative': "InputProcessing OutDataTypeStr vinit",
    'DetectRisePositive': "InputProcessing OutDataTypeStr vinit",
    'DigitalClock': "AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow FontName "
        "FontSize ForegroundColor Name NameLocation Orientation Position SampleTime ShowName Tag",
    'DirectLookupND': "DiagnosticForOutOfRangeInput InputsSelectThisObjectFromTable NumberOfTableDimensions OutMax OutMin "
        "RemoveProtectionInput SampleTime Table TableDataTypeStr",
    'DiscreteFilter': "DenAccumDataTypeStr DenCoefDataTypeStr DenCoefMax DenCoefMin DenProductDataTypeStr Denominator "
        "DenominatorSource ExternalReset FilterStructure InitialDenominatorStates InitialStates "
        "InitialStatesSource InputProcessing LockScale MultiplicandDataTypeStr NumAccumDataTypeStr "
        "NumCoefDataTypeStr NumCoefMax NumCoefMin NumProductDataTypeStr Numerator NumeratorSource "
        "OutDataTypeStr OutMax OutMin RndMeth SampleTime SaturateOnIntegerOverflow StateDataTypeStr "
        "a0EqualsOne",
    'DiscreteFir': "AccumDataTypeStr CoefDataTypeStr CoefMax CoefMin CoefSource Coefficients ExternalReset "
        "FilterStructure InitialStates InputProcessing LockScale OutDataTypeStr OutMax OutMin "
        "ProductDataTypeStr RTWStateStorageTypeQualifier RndMeth SampleTime SaturateOnIntegerOverflow "
        "ShowEnablePort StateDataTypeStr StateMustResolveToSignalObject StateName StateSignalObject "
        "StateStorageClass TapSumDataTypeStr",
    'DiscreteIntegrator': "ExternalReset IgnoreLimit InitialCondition InitialConditionSetting InitialConditionSource "
        "IntegratorMethod LimitOutput LockScale LowerSaturationLimit OutDataTypeStr OutMax OutMin "
        "RTWStateStorageTypeQualifier RndMeth SampleTime SaturateOnIntegerOverflow ShowSaturationPort "
        "ShowStatePort StateMustResolveToSignalObject StateName StateSignalObject StateStorageClass "
        "UpperSaturationLimit gainval",
    'DiscretePulseGenerator': "Amplitude AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow "
        "FontName FontSize ForegroundColor Name NameLocation Orientation Period PhaseDelay Position PulseType "
        "PulseWidth SampleTime ShowName Tag TimeSource VectorParams1D",
    'DiscreteTransferFcn': "DenAccumDataTypeStr DenCoefDataTypeStr DenCoefMax DenCoefMin DenProductDataTypeStr Denominator "
        "DenominatorSource ExternalReset FilterStructure InitialDenominatorStates InitialStates "
        "InitialStatesSource InputProcessing LockScale MultiplicandDataTypeStr NumAccumDataTypeStr "
        "NumCoefDataTypeStr NumCoefMax NumCoefMin NumProductDataTypeStr Numerator NumeratorSource "
        "OutDataTypeStr OutMax OutMin RndMeth SampleTime SaturateOnIntegerOverflow StateDataTypeStr "
        "a0EqualsOne",
    'Downsample': "AllowArbitraryFixedInput DownsamplingFactor FactorSource InitialConditions InputProcessing "
        "RateOptions SampleOffset",
    'EnablePort': "OutMax OutMin SampleTime ShowOutputPort StatesWhenEnabling",
    'EnabledOutport': "InitialOutput OutMax OutMin OutputWhenDisabled SampleTime",
    'ExtractBits': "bitIdxRange bitsToExtract numBits outScalingMode",
    'FIRDecimation': "AllowArbitraryInputLength D FilterObject FilterSource InputProcessing LockScale accumDataTypeStr "
        "accumFracLength accumLastDataTypeStr accumMode accumWordLength filtStruct firstCoeffDataTypeStr "
        "firstCoeffFracLength firstCoeffLastDataTypeStr firstCoeffMax firstCoeffMin firstCoeffMode "
        "firstCoeffWordLength framing h outputBufInitCond outputDataTypeStr outputFracLength "
        "outputLastDataTypeStr outputMax outputMin outputMode outputWordLength overflowMode "
        "prodOutputDataTypeStr prodOutputFracLength prodOutputLastDataTypeStr prodOutputMode "
        "prodOutputWordLength roundingMode",
    'FIRInterpolation': "FilterObject FilterSource InputProcessing L LockScale accumDataTypeStr accumFracLength "
        "accumLastDataTypeStr accumMode accumWordLength firstCoeffDataTypeStr firstCoeffFracLength "
        "firstCoeffLastDataTypeStr firstCoeffMax firstCoeffMin firstCoeffMode firstCoeffWordLength framing h "
        "outputBufInitCond outputDataTypeStr outputFracLength outputLastDataTypeStr outputMax outputMin "
        "outputMode outputWordLength overflowMode prodOutputDataTypeStr prodOutputFracLength "
        "prodOutputLastDataTypeStr prodOutputMode prodOutputWordLength roundingMode",
    'ForEach': "InputPartition InputPartitionDimension InputPartitionOffset InputPartitionWidth "
        "OutputConcatenationDimension",
    'From': "GotoTag IconDisplay",
    'FromWorkspace': "AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow FontName "
        "FontSize ForegroundColor Interpolate Name NameLocation Orientation OutDataTypeStr "
        "OutputAfterFinalValue Position SampleTime ShowName Tag VariableName ZeroCross",
    'Gain': "Gain LockScale Multiplication OutDataTypeStr OutMax OutMin ParamDataTypeStr ParamMax ParamMin "
        "RndMeth SampleTime SaturateOnIntegerOverflow",
    'Goto': "GotoTag IconDisplay TagVisibility",
    'GotoTagVisibility': "GotoTag",
    'Ground': "OutMax OutMin",
    'HDLCounter': "CountDataType CountDirPort CountEnbPort CountFracLen CountFrom CountFromType CountHitOutputPort "
        "CountInit CountLoadPort CountMax CountResetPort CountSampTime CountStep CountType CountWordLen "
        "OutMax OutMin ",
    'HDLFIFO': "OutMax OutMin SampleTime dataDim fifo_size mode pop_msg push_msg ratio rst_port show_empty show_full "
        "show_num",
    'HDLFIRDecimator': "CoeffMultiplier CoeffMultiplierSystolic CoefficientsDataTypeStr DecimationFactor FilterStructure "
        "FrameInputSymmOptim HDLGlobalReset LockScale NumCycles NumberOfMultipliers Numerator "
        "NumeratorPrototype NumeratorSource OptimizeSymmCoeff OutMax OutMin OutputDataTypeStr ResetInputPort "
        "SampleTime SerializationOption SimulateUsing UseMultForPow2Coeff overflowMode roundingMode",
    'HDLFIRFilter': "CoeffMultiplier CoeffMultiplierSystolic CoefficientsDataTypeStr DecimationFactor FilterStructure "
        "FrameInputSymmOptim HDLGlobalReset LockScale NumCycles NumberOfMultipliers Numerator "
        "NumeratorPrototype NumeratorSource OptimizeSymmCoeff OutMax OutMin OutputDataTypeStr ResetInputPort "
        "SampleTime SerializationOption SimulateUsing UseMultForPow2Coeff overflowMode roundingMode",
    'HDLNCO': "AccumulatorDataType AccumulatorFL AccumulatorSigned AccumulatorWL DitherSource FreqResolution "
        "Frequency LUTCompress NumDitherBits NumQuantizerAccumulatorBits OutMax OutMin OutputDataType "
        "OutputFL OutputSigned OutputWL OverflowAction PhaseIncrement PhaseIncrementSource PhaseOffset "
        "PhaseOffsetR PhaseOffsetSource PhasePort PhaseQuantization ResetAction RoundingMethod "
        "SamplesPerFrame SamplingFreq SimulateUsing Waveform",
    'HDLRAM': "AddressBits OutMax OutMin RAMInitialValue RAMType SampleTime WriteOutputValue dout_type ram_size",
    'If': "ElseIfExpressions IfExpression NumInputs ShowElse",
    'IncrementRealWorld': "OutMax OutMin ",
    'IncrementStoredInteger': "OutMax OutMin ",
    'Inport': "BusOutputAsStruct BusVirtuality DataMode ExecSpecEvents IconDisplay InputConnect Interpolate "
        "LatchByDelayingOutsideSignal LatchInputForFeedbackSignals LockScale MessageQueueCapacity "
        "MessageQueueOverwriting MessageQueueType MessageQueueUseDefaultAttributes OutDataTypeStr OutMax "
        "OutMin OutputFunctionCall Port PortDimensions SampleTime SignalType Unit UseBusObject VarSizeSig "
        "VariableName",
    'InterpolationUsingPrelookup': "DiagnosticForOutOfRangeInput ExtrapMethod IntermediateResultsDataTypeStr InternalRulePriority "
        "InterpMethod LockScale LookupTableObject NumSelectionDims NumberOfTableDimensions OutDataTypeStr "
        "OutMax OutMin RemoveProtectionIndex RequireIndexFractionAsBus RndMeth SampleTime "
        "SaturateOnIntegerOverflow Table TableDataTypeStr TableMax TableMin TableObject TableSource "
        "TableSpecification ValidIndexMayReachLast",
    'Interpolation_n-D': "ExtrapMethod InputPortMap IntermediateResultsDataTypeStr InternalRulePriority InterpMethod "
        "NumberOfTableDimensions OutDataTypeStr RndMeth SaturateOnIntegerOverflow Table TableDataTypeStr",
    'LogicalOperator': "AllPortsSameDT IconShape Inputs Operator OutDataTypeStr SampleTime",
    'Lookup1D': "ApplyAccurateEfficientRounding ApplyFullPrecisionForLinearInterpolation "
        "BeginIndexSearchUsingPreviousIndexResult BreakpointsForDimension1 BreakpointsForDimension10 "
        "BreakpointsForDimension10DataTypeStr BreakpointsForDimension10FirstPoint "
        "BreakpointsForDimension10Max BreakpointsForDimension10Min BreakpointsForDimension10Spacing "
        "BreakpointsForDimension11 BreakpointsForDimension11DataTypeStr BreakpointsForDimension11FirstPoint "
        "BreakpointsForDimension11Max BreakpointsForDimension11Min BreakpointsForDimension11Spacing "
        "BreakpointsForDimension12 BreakpointsForDimension12DataTypeStr BreakpointsForDimension12FirstPoint "
        "BreakpointsForDimension12Max BreakpointsForDimension12Min BreakpointsForDimension12Spacing "
        "BreakpointsForDimension13 BreakpointsForDimension13DataTypeStr BreakpointsForDimension13FirstPoint "
        "BreakpointsForDimension13Max BreakpointsForDimension13Min BreakpointsForDimension13Spacing "
        "BreakpointsForDimension14 BreakpointsForDimension14DataTypeStr BreakpointsForDimension14FirstPoint "
        "BreakpointsForDimension14Max BreakpointsForDimension14Min BreakpointsForDimension14Spacing "
        "BreakpointsForDimension15 BreakpointsForDimension15DataTypeStr BreakpointsForDimension15FirstPoint "
        "BreakpointsForDimension15Max BreakpointsForDimension15Min BreakpointsForDimension15Spacing "
        "BreakpointsForDimension16 BreakpointsForDimension16DataTypeStr BreakpointsForDimension16FirstPoint "
        "BreakpointsForDimension16Max BreakpointsForDimension16Min BreakpointsForDimension16Spacing "
        "BreakpointsForDimension17 BreakpointsForDimension17DataTypeStr BreakpointsForDimension17FirstPoint "
        "BreakpointsForDimension17Max BreakpointsForDimension17Min BreakpointsForDimension17Spacing "
        "BreakpointsForDimension18 BreakpointsForDimension18DataTypeStr BreakpointsForDimension18FirstPoint "
        "BreakpointsForDimension18Max BreakpointsForDimension18Min BreakpointsForDimension18Spacing "
        "BreakpointsForDimension19 BreakpointsForDimension19DataTypeStr BreakpointsForDimension19FirstPoint "
        "BreakpointsForDimension19Max BreakpointsForDimension19Min BreakpointsForDimension19Spacing "
        "BreakpointsForDimension1DataTypeStr BreakpointsForDimension1FirstPoint BreakpointsForDimension1Max "
        "BreakpointsForDimension1Min BreakpointsForDimension1Source BreakpointsForDimension1Spacing "
        "BreakpointsForDimension2 BreakpointsForDimension20 BreakpointsForDimension20DataTypeStr "
        "BreakpointsForDimension20FirstPoint BreakpointsForDimension20Max BreakpointsForDimension20Min "
        "BreakpointsForDimension20Spacing BreakpointsForDimension21 BreakpointsForDimension21DataTypeStr "
        "BreakpointsForDimension21FirstPoint BreakpointsForDimension21Max BreakpointsForDimension21Min "
        "BreakpointsForDimension21Spacing BreakpointsForDimension22 BreakpointsForDimension22DataTypeStr "
        "BreakpointsForDimension22FirstPoint BreakpointsForDimension22Max BreakpointsForDimension22Min "
        "BreakpointsForDimension22Spacing BreakpointsForDimension23 BreakpointsForDimension23DataTypeStr "
        "BreakpointsForDimension23FirstPoint BreakpointsForDimension23Max BreakpointsForDimension23Min "
        "BreakpointsForDimension23Spacing BreakpointsForDimension24 BreakpointsForDimension24DataTypeStr "
        "BreakpointsForDimension24FirstPoint BreakpointsForDimension24Max BreakpointsForDimension24Min "
        "BreakpointsForDimension24Spacing BreakpointsForDimension25 BreakpointsForDimension25DataTypeStr "
        "BreakpointsForDimension25FirstPoint BreakpointsForDimension25Max BreakpointsForDimension25Min "
        "BreakpointsForDimension25Spacing BreakpointsForDimension26 BreakpointsForDimension26DataTypeStr "
        "BreakpointsForDimension26FirstPoint BreakpointsForDimension26Max BreakpointsForDimension26Min "
        "BreakpointsForDimension26Spacing BreakpointsForDimension27 BreakpointsForDimension27DataTypeStr "
        "BreakpointsForDimension27FirstPoint BreakpointsForDimension27Max BreakpointsForDimension27Min "
        "BreakpointsForDimension27Spacing BreakpointsForDimension28 BreakpointsForDimension28DataTypeStr "
        "BreakpointsForDimension28FirstPoint BreakpointsForDimension28Max BreakpointsForDimension28Min "
        "BreakpointsForDimension28Spacing BreakpointsForDimension29 BreakpointsForDimension29DataTypeStr "
        "BreakpointsForDimension29FirstPoint BreakpointsForDimension29Max BreakpointsForDimension29Min "
        "BreakpointsForDimension29Spacing BreakpointsForDimension2DataTypeStr "
        "BreakpointsForDimension2FirstPoint BreakpointsForDimension2Max BreakpointsForDimension2Min "
        "BreakpointsForDimension2Source BreakpointsForDimension2Spacing BreakpointsForDimension3 "
        "BreakpointsForDimension30 BreakpointsForDimension30DataTypeStr BreakpointsForDimension30FirstPoint "
        "BreakpointsForDimension30Max BreakpointsForDimension30Min BreakpointsForDimension30Spacing "
        "BreakpointsForDimension3DataTypeStr BreakpointsForDimension3FirstPoint BreakpointsForDimension3Max "
        "BreakpointsForDimension3Min BreakpointsForDimension3Source BreakpointsForDimension3Spacing "
        "BreakpointsForDimension4 BreakpointsForDimension4DataTypeStr BreakpointsForDimension4FirstPoint "
        "BreakpointsForDimension4Max BreakpointsForDimension4Min BreakpointsForDimension4Spacing "
        "BreakpointsForDimension5 BreakpointsForDimension5DataTypeStr BreakpointsForDimension5FirstPoint "
        "BreakpointsForDimension5Max BreakpointsForDimension5Min BreakpointsForDimension5Spacing "
        "BreakpointsForDimension6 BreakpointsForDimension6DataTypeStr BreakpointsForDimension6FirstPoint "
        "BreakpointsForDimension6Max BreakpointsForDimension6Min BreakpointsForDimension6Spacing "
        "BreakpointsForDimension7 BreakpointsForDimension7DataTypeStr BreakpointsForDimension7FirstPoint "
        "BreakpointsForDimension7Max BreakpointsForDimension7Min BreakpointsForDimension7Spacing "
        "BreakpointsForDimension8 BreakpointsForDimension8DataTypeStr BreakpointsForDimension8FirstPoint "
        "BreakpointsForDimension8Max BreakpointsForDimension8Min BreakpointsForDimension8Spacing "
        "BreakpointsForDimension9 BreakpointsForDimension9DataTypeStr BreakpointsForDimension9FirstPoint "
        "BreakpointsForDimension9Max BreakpointsForDimension9Min BreakpointsForDimension9Spacing "
        "BreakpointsSpecification DataSpecification DiagnosticForOutOfRangeInput ExtrapMethod "
        "FractionDataTypeStr IndexSearchMethod InputSameDT IntermediateResultsDataTypeStr "
        "InternalRulePriority InterpMethod LockScale LookupTableObject MaximumIndicesForEachDimension N1 N10 "
        "N11 N12 N13 N14 N15 N16 N17 N18 N19 N2 N20 N21 N22 N23 N24 N25 N26 N27 N28 N29 N3 N30 N4 N5 N6 N7 N8 "
        "N9 NumberOfTableDimensions OutDataTypeStr OutMax OutMin RemoveProtectionInput RndMeth SampleTime "
        "SaturateOnIntegerOverflow SupportTunableSize SupportTunableTableSize Table TableDataTypeStr TableMax "
        "TableMin TableSource UseLastTableValue UseOneInputPortForAllInputData",
    'Lookup2D': "ApplyAccurateEfficientRounding ApplyFullPrecisionForLinearInterpolation "
        "BeginIndexSearchUsingPreviousIndexResult BreakpointsForDimension1 BreakpointsForDimension10 "
        "BreakpointsForDimension10DataTypeStr BreakpointsForDimension10FirstPoint "
        "BreakpointsForDimension10Max BreakpointsForDimension10Min BreakpointsForDimension10Spacing "
        "BreakpointsForDimension11 BreakpointsForDimension11DataTypeStr BreakpointsForDimension11FirstPoint "
        "BreakpointsForDimension11Max BreakpointsForDimension11Min BreakpointsForDimension11Spacing "
        "BreakpointsForDimension12 BreakpointsForDimension12DataTypeStr BreakpointsForDimension12FirstPoint "
        "BreakpointsForDimension12Max BreakpointsForDimension12Min BreakpointsForDimension12Spacing "
        "BreakpointsForDimension13 BreakpointsForDimension13DataTypeStr BreakpointsForDimension13FirstPoint "
        "BreakpointsForDimension13Max BreakpointsForDimension13Min BreakpointsForDimension13Spacing "
        "BreakpointsForDimension14 BreakpointsForDimension14DataTypeStr BreakpointsForDimension14FirstPoint "
        "BreakpointsForDimension14Max BreakpointsForDimension14Min BreakpointsForDimension14Spacing "
        "BreakpointsForDimension15 BreakpointsForDimension15DataTypeStr BreakpointsForDimension15FirstPoint "
        "BreakpointsForDimension15Max BreakpointsForDimension15Min BreakpointsForDimension15Spacing "
        "BreakpointsForDimension16 BreakpointsForDimension16DataTypeStr BreakpointsForDimension16FirstPoint "
        "BreakpointsForDimension16Max BreakpointsForDimension16Min BreakpointsForDimension16Spacing "
        "BreakpointsForDimension17 BreakpointsForDimension17DataTypeStr BreakpointsForDimension17FirstPoint "
        "BreakpointsForDimension17Max BreakpointsForDimension17Min BreakpointsForDimension17Spacing "
        "BreakpointsForDimension18 BreakpointsForDimension18DataTypeStr BreakpointsForDimension18FirstPoint "
        "BreakpointsForDimension18Max BreakpointsForDimension18Min BreakpointsForDimension18Spacing "
        "BreakpointsForDimension19 BreakpointsForDimension19DataTypeStr BreakpointsForDimension19FirstPoint "
        "BreakpointsForDimension19Max BreakpointsForDimension19Min BreakpointsForDimension19Spacing "
        "BreakpointsForDimension1DataTypeStr BreakpointsForDimension1FirstPoint BreakpointsForDimension1Max "
        "BreakpointsForDimension1Min BreakpointsForDimension1Source BreakpointsForDimension1Spacing "
        "BreakpointsForDimension2 BreakpointsForDimension20 BreakpointsForDimension20DataTypeStr "
        "BreakpointsForDimension20FirstPoint BreakpointsForDimension20Max BreakpointsForDimension20Min "
        "BreakpointsForDimension20Spacing BreakpointsForDimension21 BreakpointsForDimension21DataTypeStr "
        "BreakpointsForDimension21FirstPoint BreakpointsForDimension21Max BreakpointsForDimension21Min "
        "BreakpointsForDimension21Spacing BreakpointsForDimension22 BreakpointsForDimension22DataTypeStr "
        "BreakpointsForDimension22FirstPoint BreakpointsForDimension22Max BreakpointsForDimension22Min "
        "BreakpointsForDimension22Spacing BreakpointsForDimension23 BreakpointsForDimension23DataTypeStr "
        "BreakpointsForDimension23FirstPoint BreakpointsForDimension23Max BreakpointsForDimension23Min "
        "BreakpointsForDimension23Spacing BreakpointsForDimension24 BreakpointsForDimension24DataTypeStr "
        "BreakpointsForDimension24FirstPoint BreakpointsForDimension24Max BreakpointsForDimension24Min "
        "BreakpointsForDimension24Spacing BreakpointsForDimension25 BreakpointsForDimension25DataTypeStr "
        "BreakpointsForDimension25FirstPoint BreakpointsForDimension25Max BreakpointsForDimension25Min "
        "BreakpointsForDimension25Spacing BreakpointsForDimension26 BreakpointsForDimension26DataTypeStr "
        "BreakpointsForDimension26FirstPoint BreakpointsForDimension26Max BreakpointsForDimension26Min "
        "BreakpointsForDimension26Spacing BreakpointsForDimension27 BreakpointsForDimension27DataTypeStr "
        "BreakpointsForDimension27FirstPoint BreakpointsForDimension27Max BreakpointsForDimension27Min "
        "BreakpointsForDimension27Spacing BreakpointsForDimension28 BreakpointsForDimension28DataTypeStr "
        "BreakpointsForDimension28FirstPoint BreakpointsForDimension28Max BreakpointsForDimension28Min "
        "BreakpointsForDimension28Spacing BreakpointsForDimension29 BreakpointsForDimension29DataTypeStr "
        "BreakpointsForDimension29FirstPoint BreakpointsForDimension29Max BreakpointsForDimension29Min "
        "BreakpointsForDimension29Spacing BreakpointsForDimension2DataTypeStr "
        "BreakpointsForDimension2FirstPoint BreakpointsForDimension2Max BreakpointsForDimension2Min "
        "BreakpointsForDimension2Source BreakpointsForDimension2Spacing BreakpointsForDimension3 "
        "BreakpointsForDimension30 BreakpointsForDimension30DataTypeStr BreakpointsForDimension30FirstPoint "
        "BreakpointsForDimension30Max BreakpointsForDimension30Min BreakpointsForDimension30Spacing "
        "BreakpointsForDimension3DataTypeStr BreakpointsForDimension3FirstPoint BreakpointsForDimension3Max "
        "BreakpointsForDimension3Min BreakpointsForDimension3Source BreakpointsForDimension3Spacing "
        "BreakpointsForDimension4 BreakpointsForDimension4DataTypeStr BreakpointsForDimension4FirstPoint "
        "BreakpointsForDimension4Max BreakpointsForDimension4Min BreakpointsForDimension4Spacing "
        "BreakpointsForDimension5 BreakpointsForDimension5DataTypeStr BreakpointsForDimension5FirstPoint "
        "BreakpointsForDimension5Max BreakpointsForDimension5Min BreakpointsForDimension5Spacing "
        "BreakpointsForDimension6 BreakpointsForDimension6DataTypeStr BreakpointsForDimension6FirstPoint "
        "BreakpointsForDimension6Max BreakpointsForDimension6Min BreakpointsForDimension6Spacing "
        "BreakpointsForDimension7 BreakpointsForDimension7DataTypeStr BreakpointsForDimension7FirstPoint "
        "BreakpointsForDimension7Max BreakpointsForDimension7Min BreakpointsForDimension7Spacing "
        "BreakpointsForDimension8 BreakpointsForDimension8DataTypeStr BreakpointsForDimension8FirstPoint "
        "BreakpointsForDimension8Max BreakpointsForDimension8Min BreakpointsForDimension8Spacing "
        "BreakpointsForDimension9 BreakpointsForDimension9DataTypeStr BreakpointsForDimension9FirstPoint "
        "BreakpointsForDimension9Max BreakpointsForDimension9Min BreakpointsForDimension9Spacing "
        "BreakpointsSpecification DataSpecification DiagnosticForOutOfRangeInput ExtrapMethod "
        "FractionDataTypeStr IndexSearchMethod InputSameDT IntermediateResultsDataTypeStr "
        "InternalRulePriority InterpMethod LockScale LookupTableObject MaximumIndicesForEachDimension N1 N10 "
        "N11 N12 N13 N14 N15 N16 N17 N18 N19 N2 N20 N21 N22 N23 N24 N25 N26 N27 N28 N29 N3 N30 N4 N5 N6 N7 N8 "
        "N9 NumberOfTableDimensions OutDataTypeStr OutMax OutMin RemoveProtectionInput RndMeth SampleTime "
        "SaturateOnIntegerOverflow SupportTunableSize SupportTunableTableSize Table TableDataTypeStr TableMax "
        "TableMin TableSource UseLastTableValue UseOneInputPortForAllInputData",
    'LookupND': "ApplyAccurateEfficientRounding ApplyFullPrecisionForLinearInterpolation "
        "BeginIndexSearchUsingPreviousIndexResult BreakpointsForDimension1 BreakpointsForDimension10 "
        "BreakpointsForDimension10DataTypeStr BreakpointsForDimension10FirstPoint "
        "BreakpointsForDimension10Max BreakpointsForDimension10Min BreakpointsForDimension10Spacing "
        "BreakpointsForDimension11 BreakpointsForDimension11DataTypeStr BreakpointsForDimension11FirstPoint "
        "BreakpointsForDimension11Max BreakpointsForDimension11Min BreakpointsForDimension11Spacing "
        "BreakpointsForDimension12 BreakpointsForDimension12DataTypeStr BreakpointsForDimension12FirstPoint "
        "BreakpointsForDimension12Max BreakpointsForDimension12Min BreakpointsForDimension12Spacing "
        "BreakpointsForDimension13 BreakpointsForDimension13DataTypeStr BreakpointsForDimension13FirstPoint "
        "BreakpointsForDimension13Max BreakpointsForDimension13Min BreakpointsForDimension13Spacing "
        "BreakpointsForDimension14 BreakpointsForDimension14DataTypeStr BreakpointsForDimension14FirstPoint "
        "BreakpointsForDimension14Max BreakpointsForDimension14Min BreakpointsForDimension14Spacing "
        "BreakpointsForDimension15 BreakpointsForDimension15DataTypeStr BreakpointsForDimension15FirstPoint "
        "BreakpointsForDimension15Max BreakpointsForDimension15Min BreakpointsForDimension15Spacing "
        "BreakpointsForDimension16 BreakpointsForDimension16DataTypeStr BreakpointsForDimension16FirstPoint "
        "BreakpointsForDimension16Max BreakpointsForDimension16Min BreakpointsForDimension16Spacing "
        "BreakpointsForDimension17 BreakpointsForDimension17DataTypeStr BreakpointsForDimension17FirstPoint "
        "BreakpointsForDimension17Max BreakpointsForDimension17Min BreakpointsForDimension17Spacing "
        "BreakpointsForDimension18 BreakpointsForDimension18DataTypeStr BreakpointsForDimension18FirstPoint "
        "BreakpointsForDimension18Max BreakpointsForDimension18Min BreakpointsForDimension18Spacing "
        "BreakpointsForDimension19 BreakpointsForDimension19DataTypeStr BreakpointsForDimension19FirstPoint "
        "BreakpointsForDimension19Max BreakpointsForDimension19Min BreakpointsForDimension19Spacing "
        "BreakpointsForDimension1DataTypeStr BreakpointsForDimension1FirstPoint BreakpointsForDimension1Max "
        "BreakpointsForDimension1Min BreakpointsForDimension1Source BreakpointsForDimension1Spacing "
        "BreakpointsForDimension2 BreakpointsForDimension20 BreakpointsForDimension20DataTypeStr "
        "BreakpointsForDimension20FirstPoint BreakpointsForDimension20Max BreakpointsForDimension20Min "
        "BreakpointsForDimension20Spacing BreakpointsForDimension21 BreakpointsForDimension21DataTypeStr "
        "BreakpointsForDimension21FirstPoint BreakpointsForDimension21Max BreakpointsForDimension21Min "
        "BreakpointsForDimension21Spacing BreakpointsForDimension22 BreakpointsForDimension22DataTypeStr "
        "BreakpointsForDimension22FirstPoint BreakpointsForDimension22Max BreakpointsForDimension22Min "
        "BreakpointsForDimension22Spacing BreakpointsForDimension23 BreakpointsForDimension23DataTypeStr "
        "BreakpointsForDimension23FirstPoint BreakpointsForDimension23Max BreakpointsForDimension23Min "
        "BreakpointsForDimension23Spacing BreakpointsForDimension24 BreakpointsForDimension24DataTypeStr "
        "BreakpointsForDimension24FirstPoint BreakpointsForDimension24Max BreakpointsForDimension24Min "
        "BreakpointsForDimension24Spacing BreakpointsForDimension25 BreakpointsForDimension25DataTypeStr "
        "BreakpointsForDimension25FirstPoint BreakpointsForDimension25Max BreakpointsForDimension25Min "
        "BreakpointsForDimension25Spacing BreakpointsForDimension26 BreakpointsForDimension26DataTypeStr "
        "BreakpointsForDimension26FirstPoint BreakpointsForDimension26Max BreakpointsForDimension26Min "
        "BreakpointsForDimension26Spacing BreakpointsForDimension27 BreakpointsForDimension27DataTypeStr "
        "BreakpointsForDimension27FirstPoint BreakpointsForDimension27Max BreakpointsForDimension27Min "
        "BreakpointsForDimension27Spacing BreakpointsForDimension28 BreakpointsForDimension28DataTypeStr "
        "BreakpointsForDimension28FirstPoint BreakpointsForDimension28Max BreakpointsForDimension28Min "
        "BreakpointsForDimension28Spacing BreakpointsForDimension29 BreakpointsForDimension29DataTypeStr "
        "BreakpointsForDimension29FirstPoint BreakpointsForDimension29Max BreakpointsForDimension29Min "
        "BreakpointsForDimension29Spacing BreakpointsForDimension2DataTypeStr "
        "BreakpointsForDimension2FirstPoint BreakpointsForDimension2Max BreakpointsForDimension2Min "
        "BreakpointsForDimension2Source BreakpointsForDimension2Spacing BreakpointsForDimension3 "
        "BreakpointsForDimension30 BreakpointsForDimension30DataTypeStr BreakpointsForDimension30FirstPoint "
        "BreakpointsForDimension30Max BreakpointsForDimension30Min BreakpointsForDimension30Spacing "
        "BreakpointsForDimension3DataTypeStr BreakpointsForDimension3FirstPoint BreakpointsForDimension3Max "
        "BreakpointsForDimension3Min BreakpointsForDimension3Source BreakpointsForDimension3Spacing "
        "BreakpointsForDimension4 BreakpointsForDimension4DataTypeStr BreakpointsForDimension4FirstPoint "
        "BreakpointsForDimension4Max BreakpointsForDimension4Min BreakpointsForDimension4Source "
        "BreakpointsForDimension4Spacing BreakpointsForDimension5 BreakpointsForDimension5DataTypeStr "
        "BreakpointsForDimension5FirstPoint BreakpointsForDimension5Max BreakpointsForDimension5Min "
        "BreakpointsForDimension5Spacing BreakpointsForDimension6 BreakpointsForDimension6DataTypeStr "
        "BreakpointsForDimension6FirstPoint BreakpointsForDimension6Max BreakpointsForDimension6Min "
        "BreakpointsForDimension6Spacing BreakpointsForDimension7 BreakpointsForDimension7DataTypeStr "
        "BreakpointsForDimension7FirstPoint BreakpointsForDimension7Max BreakpointsForDimension7Min "
        "BreakpointsForDimension7Spacing BreakpointsForDimension8 BreakpointsForDimension8DataTypeStr "
        "BreakpointsForDimension8FirstPoint BreakpointsForDimension8Max BreakpointsForDimension8Min "
        "BreakpointsForDimension8Spacing BreakpointsForDimension9 BreakpointsForDimension9DataTypeStr "
        "BreakpointsForDimension9FirstPoint BreakpointsForDimension9Max BreakpointsForDimension9Min "
        "BreakpointsForDimension9Spacing BreakpointsSpecification DataSpecification "
        "DiagnosticForOutOfRangeInput ExtrapMethod FractionDataTypeStr IndexSearchMethod InputSameDT "
        "IntermediateResultsDataTypeStr InternalRulePriority InterpMethod LockScale LookupTableObject "
        "MaximumIndicesForEachDimension N1 N10 N11 N12 N13 N14 N15 N16 N17 N18 N19 N2 N20 N21 N22 N23 N24 N25 "
        "N26 N27 N28 N29 N3 N30 N4 N5 N6 N7 N8 N9 NumberOfTableDimensions OutDataTypeStr OutMax OutMin "
        "RemoveProtectionInput RndMeth SampleTime SaturateOnIntegerOverflow SupportTunableSize "
        "SupportTunableTableSize Table TableDataTypeStr TableMax TableMin TableSource UseLastTableValue "
        "UseOneInputPortForAllInputData",
    'MagnitudeAngleToComplex': "ApproximationMethod Input NumberOfIterations SampleTime ScaleReciprocalGainFactor",
    'ManualSwitch': "OutMax OutMin SampleTime sw",
    'Math': "Operator OutDataTypeStr OutMax OutMin OutputSignalType RndMeth SampleTime SaturateOnIntegerOverflow",
    'Merge': "InitialOutput Inputs",
    'MinMax': "CollapseDim CollapseMode Function InputSameDT Inputs LockScale OutDataTypeStr OutMax OutMin RndMeth "
        "SampleTime SaturateOnIntegerOverflow ZeroCross",
    'MultiportSwitch': "AllowDiffInputSizes DataPortForDefault DataPortIndices DataPortOrder DiagnosticForDefault "
        "InputSameDT Inputs LockScale OutDataTypeStr OutMax OutMin RndMeth SampleTime "
        "SaturateOnIntegerOverflow",
    'Mux': "BusObject DisplayOption Inputs NonVirtualBus UseBusObject",
    'Outport': "BusOutputAsStruct BusVirtuality DataMode EnsureOutportIsVirtual IconDisplay InitialOutput LockScale "
        "MustResolveToSignalObject OutDataTypeStr OutMax OutMin OutputFunctionCall OutputWhenDisabled "
        "OutputWhenUnConnected OutputWhenUnconnectedValue Port PortDimensions SampleTime SignalName "
        "SignalObject SignalType StorageClass Unit UseBusObject VarSizeSig "
        "VectorParamsAs1DForOutWhenUnconnected",
    'PreLookup': "BreakpointDataTypeStr BreakpointsData BreakpointsFirstPoint BreakpointsNumPoints BreakpointsSpacing "
        "BreakpointsSpecification ExtrapMethod FractionDataTypeStr IndexDataTypeStr InputPortMap RndMeth "
        "UseLastBreakpoint",
    'Prelookup': "BeginIndexSearchUsingPreviousIndexResult BreakpointDataTypeStr BreakpointMax BreakpointMin "
        "BreakpointObject BreakpointsData BreakpointsDataSource BreakpointsFirstPoint BreakpointsNumPoints "
        "BreakpointsSpacing BreakpointsSpecification DiagnosticForOutOfRangeInput ExtrapMethod "
        "FractionDataTypeStr IndexDataTypeStr IndexSearchMethod LockScale OutputOnlyTheIndex OutputSelection "
        "ProcessOutOfRangeInput RemoveProtectionInput RndMeth SampleTime UseLastBreakpoint",
    'Product': "CollapseDim CollapseMode InputSameDT Inputs LockScale Multiplication OutDataTypeStr OutMax OutMin "
        "RndMeth SampleTime SaturateOnIntegerOverflow",
    'PulseGenerator': "Amplitude AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow "
        "FontName FontSize ForegroundColor Name NameLocation Orientation Period PhaseDelay Position PulseType "
        "PulseWidth SampleTime ShowName Tag TimeSource VectorParams1D",
    'Ramp': "AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow FontName "
        "FontSize ForegroundColor InitialOutput Name NameLocation Orientation Position ShowName Tag "
        "VectorParams1D X0 slope start",
    'RandomNumber': "AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow FontName "
        "FontSize ForegroundColor Mean Name NameLocation Orientation Position SampleTime Seed ShowName Tag "
        "Variance VectorParams1D",
    'RateLimiter': "FallingSlewLimit InitialCondition LinearizeAsGain RisingSlewLimit SampleTimeMode",
    'RateTransition': "Deterministic InitialCondition Integrity OutPortSampleTime OutPortSampleTimeMultiple "
        "OutPortSampleTimeOpt",
    'RealImagToComplex': "ConstantPart Input OutMax OutMin SampleTime",
    'RelationalOperator': "InputSameDT Operator OutDataTypeStr RndMeth SampleTime ZeroCross",
    'Relay': "OffOutputValue OffSwitchValue OnOutputValue OnSwitchValue OutDataTypeStr ZeroCross",
    'Repeat': "FactorSource InputProcessing N Nmax OutMax OutMin RateOptions SampleTime ic mode",
    'RepeatingSequence': "AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow FontName "
        "FontSize ForegroundColor Name NameLocation Orientation Position ShowName Tag rep_seq_t rep_seq_y",
    'RepeatingSequenceInterpolated': "AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow FontName "
        "FontSize ForegroundColor LockScale LookUpMeth Name NameLocation Orientation OutDataTypeStr OutMax "
        "OutMin OutValues Position ShowName Tag TimeValues tsamp",
    'RepeatingSequenceStair': "AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow FontName "
        "FontSize ForegroundColor LockScale Name NameLocation Orientation OutDataTypeStr OutMax OutMin "
        "OutValues Position ShowName Tag tsamp",
    'ResetPort': "ResetTriggerType",
    'Reshape': "OutMax OutMin OutputDimensionality OutputDimensions ",
    'Rounding': "Operator SampleTime",
    'Saturation': "LinearizeAsGain LockScale LowerLimit OutDataTypeStr OutMax OutMin OutputSaturationStatus RndMeth "
        "SampleTime UpperLimit ZeroCross",
    'SaturationDynamic': "OutDataTypeStr",
    'Selector': "IndexMode IndexOptionArray IndexOptions IndexParamArray Indices InputPortWidth NumberOfDimensions "
        "OutputSizeArray OutputSizes RuntimeRangeChecks SampleTime",
    'ShiftArithmetic': "BinPtShiftNumber BitShiftDirection BitShiftNumber BitShiftNumberSource CheckOORBitShift "
        "DiagnosticForOORShift",
    'SignalGenerator': "Amplitude AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow "
        "FontName FontSize ForegroundColor Frequency Name NameLocation Orientation Position ShowName Tag "
        "TimeSource Units VectorParams1D WaveForm",
    'SignalSpecification': "Dimensions OutDataTypeStr OutMax OutMin SampleTime",
    'Signum': "SampleTime ZeroCross",
    'Sin': "Amplitude AttributesFormatString BackgroundColor Bias ContentPreviewEnabled Description DropShadow "
        "FontName FontSize ForegroundColor Frequency Name NameLocation Offset Orientation Phase Position "
        "SampleTime Samples ShowName SineType Tag TimeSource VectorParams1D",
    'Sine': "Amplitude AttributesFormatString BackgroundColor Bias ContentPreviewEnabled Description DropShadow "
        "FontName FontSize ForegroundColor Frequency Name NameLocation Offset Orientation Phase Position "
        "SampleTime Samples ShowName SineType Tag TimeSource VectorParams1D",
    'SineWave': "Amplitude AttributesFormatString BackgroundColor Bias ContentPreviewEnabled Description DropShadow "
        "FontName FontSize ForegroundColor Frequency Name NameLocation Offset Orientation Phase Position "
        "SampleTime Samples ShowName SineType Tag TimeSource VectorParams1D",
    'Sqrt': "AlgorithmType IntermediateResultsDataTypeStr Iterations LockScale Operator OutDataTypeStr OutMax "
        "OutMin OutputSignalType RndMeth RsqrtAlgorithmType SampleTime SaturateOnIntegerOverflow "
        "SqrtAlgorithmType",
    'StateControl': "OutMax OutMin SampleTime StateControl",
    'Step': "After AttributesFormatString BackgroundColor Before ContentPreviewEnabled Description DropShadow "
        "FinalValue FontName FontSize ForegroundColor InitialValue Name NameLocation Orientation "
        "OutDataTypeStr Position SampleTime ShowName Tag Time VectorParams1D ZeroCross",
    'Sum': "AccumDataTypeStr CollapseDim CollapseMode IconShape InputSameDT Inputs LockScale OutDataTypeStr "
        "OutMax OutMin RndMeth SampleTime SaturateOnIntegerOverflow",
    'Switch': "AllowDiffInputSizes Criteria InputSameDT LockScale OutDataTypeStr OutMax OutMin RndMeth SampleTime "
        "SaturateOnIntegerOverflow Threshold ZeroCross",
    'SwitchCase': "CaseConditions ShowDefaultCase",
    'TappedDelay': "DelayOrder NumDelays OutMax OutMin includeCurrent samptime vinit",
    'TappedDelayEnabledSynchronous': "DelayOrder NumDelays OutMax OutMin SampleTime includeCurrent samptime vinit",
    'Terminator': "",
    'TriggerPort': "StatesWhenEnabling TriggerType",
    'Trigonometry': "ApproximationMethod NumberOfIterations Operator OutputSignalType SampleTime",
    'UnaryMinus': "SampleTime SaturateOnIntegerOverflow",
    'UniformRandomNumber': "AttributesFormatString BackgroundColor ContentPreviewEnabled Description DropShadow FontName "
        "FontSize ForegroundColor Maximum Minimum Name NameLocation Orientation Position SampleTime Seed "
        "ShowName Tag VectorParams1D",
    'UnitDelay': "CodeGenStateStorageTypeQualifier InitialCondition InputProcessing SampleTime "
        "StateMustResolveToSignalObject StateName StateSignalObject StateStorageClass",
    'UnitDelayEnabledResettableSynchronous': "InitialCondition OutMax OutMin SampleTime",
    'UnitDelayEnabledSynchronous': "InitialCondition OutMax OutMin SampleTime",
    'UnitDelayResettableSynchronous': "InitialCondition OutMax OutMin SampleTime",
    'Upsample': "FactorSource InitialConditions InputProcessing MaxUpsamplingFactor RateOptions SampleOffset "
        "UpsamplingFactor mode",
    'WrapToZero': "Threshold",
    'ZeroOrderHold': "SampleTime",
}
NAMES = {t: frozenset(v.split()) for t, v in NAMES.items()}
